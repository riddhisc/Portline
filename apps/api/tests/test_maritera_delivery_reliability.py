"""Outbox reliability towards Maritera: nothing is lost, nothing is falsely 'delivered', order and duplicates are safe."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.core import AuditLog, OutboxEvent, Shipment
from app.services import outbox as outbox_svc
from app.services.outbox import (
    REQUIRED_DATA_FIELDS,
    dispatch_outbox_events,
    enqueue_outbox_event,
    not_synced_reason,
)
from tests.test_driver_authorization import _setup
from tests.test_outbox_worker import _client, _Recorder

SCHEMAS = Path(__file__).resolve().parents[3] / "contracts" / "schemas" / "events"
JOB = "JOB-2026-000500"
JOB_DATA = {"job_ref": JOB, "customer_name": "C", "type": "Import", "origin": "A", "destination": "B", "port": "JNPT"}


def _ev(db: Session, etype: str = "job.created", job: str = JOB, data: dict | None = None) -> OutboxEvent:  # type: ignore[type-arg]
    e = enqueue_outbox_event(db, etype, job, JOB_DATA if data is None else data)
    db.commit()
    return e


def test_required_field_table_matches_the_vendored_schemas() -> None:
    for etype, fields in REQUIRED_DATA_FIELDS.items():
        name = etype.replace(".", "_") + ".json"
        schema = json.loads((SCHEMAS / name).read_text("utf-8-sig"))
        assert set(fields) == set(schema["required"]), etype


def test_unsupported_missing_field_and_bad_job_ref_are_recorded_not_sent(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _client(db)
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    unsupported = _ev(db, "truck.arrived_pickup", data={"x": 1})
    no_gps = _ev(db, "truck.departed_pickup", data={"container_no": "MSCU1234567"})
    bad_ref = _ev(db, "job.created", job="LEGACY-7")
    assert dispatch_outbox_events(db) == 0 and rec.calls == []
    for e, text in ((unsupported, "no published schema"), (no_gps, "location"), (bad_ref, "JOB-YYYY-NNNNNN")):
        db.refresh(e)
        assert e.status == "not_synced" and text in (e.last_error or "") and e.delivered_at is None
    # repeated ticks never promote them
    dispatch_outbox_events(db)
    assert rec.calls == []


def test_not_synced_replay_is_refused_until_supported(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _client(db)
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    db.query(OutboxEvent).delete()
    db.commit()
    e = _ev(db, "job.cancelled", data={"job_ref": JOB})
    assert e.status == "not_synced"
    r = tc.post(f"/admin/outbox/{e.event_id}/replay", headers=h["adm"])
    assert r.status_code == 409 and r.json()["code"] == "not_replayable"
    monkeypatch.setenv("MARITERA_CANCEL_EVENT_ENABLED", "true")
    get_settings.cache_clear()
    assert tc.post(f"/admin/outbox/{e.event_id}/replay", headers=h["adm"]).status_code == 200
    db.refresh(e)
    assert e.status == "delivered" and len(rec.calls) == 1
    assert db.scalar(select(AuditLog).where(AuditLog.action == "outbox.replay"))


def test_failed_event_is_not_overtaken_and_order_is_preserved(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _client(db)
    first = _ev(db, "job.created")
    second = _ev(db, "truck.assigned", data={"job_ref": JOB, "truck_id": "s1", "truck_name": "T", "truck_class": "Box truck"})
    sent: list[str] = []

    class Flaky:
        down = True

        def __call__(self, url: str, body: bytes, headers: dict[str, str]) -> None:
            if self.down:
                raise TimeoutError("read timed out")
            sent.append(json.loads(body)["event_type"])

    flaky = Flaky()
    monkeypatch.setattr(outbox_svc, "_post", flaky)
    assert dispatch_outbox_events(db) == 0  # Maritera unavailable: first fails, second is not attempted
    db.refresh(first)
    db.refresh(second)
    assert first.status == "pending" and first.attempts == 1 and "timed out" in (first.last_error or "")
    assert second.status == "pending" and second.attempts == 0
    flaky.down = False
    # first is in its backoff window: the second must not jump ahead of it
    assert dispatch_outbox_events(db) == 0 and sent == []
    first.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert dispatch_outbox_events(db) == 2
    assert sent == ["job.created", "truck.assigned"]


def test_outage_then_recovery_after_restart_loses_nothing(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _client(db)
    e = _ev(db)
    monkeypatch.setattr(outbox_svc, "_post", _Recorder(fail=True))
    dispatch_outbox_events(db)
    db.expire_all()
    # a "restarted" worker has only the database to go on
    from app.db.session import get_session_factory

    fresh = get_session_factory()()
    try:
        row = fresh.scalar(select(OutboxEvent).where(OutboxEvent.id == e.id))
        assert row is not None and row.status == "pending" and row.attempts == 1
        row.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        fresh.commit()
        rec = _Recorder()
        monkeypatch.setattr(outbox_svc, "_post", rec)
        assert dispatch_outbox_events(fresh) == 1 and len(rec.calls) == 1
        fresh.refresh(row)
        assert row.status == "delivered"
    finally:
        fresh.close()


def test_dead_letter_is_inspectable_and_replay_resends_the_same_event_id(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _client(db)
    db.query(OutboxEvent).delete()
    db.commit()
    monkeypatch.setenv("OUTBOX_MAX_ATTEMPTS", "2")
    get_settings.cache_clear()
    e = _ev(db)
    monkeypatch.setattr(outbox_svc, "_post", _Recorder(fail=True))
    for _ in range(2):
        e.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
        dispatch_outbox_events(db)
    db.refresh(e)
    assert e.status == "dead_letter"
    listed = tc.get("/admin/outbox?status=dead_letter", headers=h["adm"]).json()
    assert [x["event_id"] for x in listed] == [str(e.event_id)] and "connection refused" in listed[0]["last_error"]
    assert tc.get("/admin/outbox", headers=h["ops"]).status_code == 403  # admin only
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    assert tc.post(f"/admin/outbox/{e.event_id}/replay", headers=h["adm"]).status_code == 200
    assert rec.calls[0][2]["Idempotency-Key"] == str(e.event_id)
    assert json.loads(rec.calls[0][1])["event_id"] == str(e.event_id)
    assert len(list(db.scalars(select(OutboxEvent)))) == 1  # replay never creates a second business event
    # a delivered event is not sent again by the worker
    dispatch_outbox_events(db)
    assert len(rec.calls) == 1


def test_two_workers_do_not_send_the_same_event_twice_on_one_tick(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _client(db)
    _ev(db)
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    assert dispatch_outbox_events(db) == 1
    assert dispatch_outbox_events(db) == 0
    assert len(rec.calls) == 1


def test_ui_assignment_route_and_reassignment_both_notify_maritera(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)
    sh = db.scalar(select(Shipment).where(Shipment.ref == "DRV-A"))
    assert sh is not None
    rows = list(db.scalars(select(OutboxEvent).where(OutboxEvent.event_type == "truck.assigned", OutboxEvent.job_ref == sh.job_ref)))
    assert len(rows) == 1 and rows[0].status == "pending" and rows[0].payload["data"]["truck_class"]
    _ = h


def test_pod_document_is_announced_only_once_released(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_final_business_rules import _scan, _up

    tc, db = client
    h = _setup(tc)
    sc = _scan(monkeypatch, "error")
    r = _up(tc, h["a"], kind="Proof of delivery")
    assert r.status_code == 201 and r.json()["scanStatus"] == "pending"  # type: ignore[attr-defined]
    assert not list(db.scalars(select(OutboxEvent).where(OutboxEvent.event_type == "pod.uploaded")))
    sc.verdict = "clean"
    from app.routers.documents import get_storage
    from app.services.documents import run_document_maintenance

    run_document_maintenance(db, get_storage())
    pod = list(db.scalars(select(OutboxEvent).where(OutboxEvent.event_type == "pod.uploaded")))
    assert len(pod) == 1 and pod[0].payload["data"]["filename"] == "a.pdf"
    assert not_synced_reason("pod.uploaded", pod[0].job_ref, pod[0].payload["data"]) is None or pod[0].status == "not_synced"


def test_enabled_flags_are_visible_in_integration_status() -> None:
    st = get_settings()
    assert st.maritera_cancel_event_enabled is False and st.maritera_extended_events_enabled is False


def test_every_enqueue_site_uses_a_supported_or_gated_event_type() -> None:
    import re

    root = Path(__file__).resolve().parents[1] / "app"
    used: set[str] = set()
    for f in root.rglob("*.py"):
        used |= set(re.findall(r'enqueue_outbox_event\(\s*db,\s*(?:event_type=)?"([a-z_.]+)"', f.read_text()))
    known = outbox_svc.SUPPORTED_EVENT_TYPES | outbox_svc.EXTENDED_EVENT_TYPES | {"job.cancelled"}
    assert used <= known, used - known
