"""The six approved Maritera integration corrections: placeholders, job.created, 4xx/429, ordering, POD gate, cancel."""

import json
import os
import threading
import uuid
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.core import AuditLog, Document, InboundEvent, OutboxEvent, PickupRequest, Shipment
from app.services import documents as doc_svc
from app.services import outbox as outbox_svc
from app.services.jobs import handle_inbound_fortline_event
from app.services.outbox import dispatch_outbox_events, enqueue_outbox_event, parse_retry_after
from tests.test_driver_authorization import _setup
from tests.test_final_business_rules import PDF, _scan, _ship, _up
from tests.test_outbox_worker import _client, _Recorder

DATA = {"job_ref": "x", "customer_name": "C", "type": "Import", "origin": "A", "destination": "B", "port": "JNPT"}


def _events(db: Session, job_ref: str | None = None) -> list[OutboxEvent]:
    db.expire_all()
    q = select(OutboxEvent).order_by(OutboxEvent.created_at, OutboxEvent.id)
    if job_ref:
        q = q.where(OutboxEvent.job_ref == job_ref)
    return list(db.scalars(q))


def _job_ref(db: Session, ref: str) -> str:
    return str(db.scalar(select(Shipment.job_ref).where(Shipment.ref == ref)))


def _ev(db: Session, etype: str, job: str, data: dict | None = None) -> OutboxEvent:  # type: ignore[type-arg]
    e = enqueue_outbox_event(db, etype, job, {**DATA, "job_ref": job} if data is None else data)
    db.commit()
    return e


def _release_creation(tc: TestClient, db: Session, adm: dict[str, str], ref: str) -> None:
    """UI test jobs have no origin/destination, so their job.created is held; supply them as an admin would."""
    created = _events(db, _job_ref(db, ref))[0]
    assert created.event_type == "job.created"
    if created.status == "not_synced":
        r = tc.post(f"/admin/outbox/{created.event_id}/replay", headers=adm, json={"supply": {"origin": "Pune", "destination": "Bhiwandi"}})
        assert r.status_code == 200, r.text


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def _status_error(code: int, headers: dict[str, str] | None = None) -> httpx.HTTPStatusError:
    req = httpx.Request("POST", "http://fortline.test/x")
    return httpx.HTTPStatusError("err", request=req, response=httpx.Response(code, request=req, headers=headers or {}, text="nope"))


# ------------------------------------------------------------ 1. no placeholder recipient information
def test_missing_recipient_info_is_held_not_invented_and_recoverable(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _client(db)
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    _release_creation(tc, db, h["adm"], "DRV-A")
    assert tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": "truck.arrived_consignee"}).status_code == 201
    assert tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": "delivery.completed"}).status_code == 201
    jr = _job_ref(db, "DRV-A")
    held = {e.event_type: e for e in _events(db, jr) if e.event_type in ("truck.arrived_consignee", "delivery.completed")}
    for etype, field in (("truck.arrived_consignee", "consignee_address"), ("delivery.completed", "received_by")):
        e = held[etype]
        assert e.status == "not_synced" and field in (e.last_error or "")
        assert field not in e.payload["data"]
        assert "not recorded" not in json.dumps(e.payload).lower()
    dispatch_outbox_events(db)
    assert not any(json.loads(c[1])["event_type"] in held for c in rec.calls)

    ev = held["delivery.completed"]
    original_id, original_reason = str(ev.event_id), ev.last_error
    # still blocked without genuine info, and a field that was not missing cannot be rewritten
    assert tc.post(f"/admin/outbox/{original_id}/replay", headers=h["adm"]).status_code == 409
    bad = tc.post(f"/admin/outbox/{original_id}/replay", headers=h["adm"], json={"supply": {"delivered_at": "2020-01-01"}})
    assert bad.status_code == 422
    ok = tc.post(f"/admin/outbox/{original_id}/replay", headers=h["adm"], json={"supply": {"received_by": "R. Mehta"}})
    assert ok.status_code == 200, ok.text
    after = next(e for e in _events(db, jr) if e.event_type == "delivery.completed")
    assert str(after.event_id) == original_id and after.status == "delivered"
    sent = [json.loads(c[1]) for c in rec.calls if json.loads(c[1])["event_type"] == "delivery.completed"]
    assert len(sent) == 1 and sent[0]["data"]["received_by"] == "R. Mehta" and sent[0]["event_id"] == original_id
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "outbox.replay", AuditLog.entity_id == original_id))
    assert audit is not None and audit.after["original_reason"] == original_reason  # type: ignore[index]
    assert "received_by" not in audit.after["original_data"] and audit.after["supplied_fields"] == ["received_by"]  # type: ignore[index]


def test_genuine_recipient_info_is_sent_as_given(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _client(db)
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    _release_creation(tc, db, h["adm"], "DRV-A")
    assert tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": "delivery.completed", "payload": {"received_by": " S. Rao "}}).status_code == 201
    dispatch_outbox_events(db)
    sent = [json.loads(c[1]) for c in rec.calls if json.loads(c[1])["event_type"] == "delivery.completed"]
    assert len(sent) == 1 and sent[0]["data"]["received_by"] == "S. Rao"


# ------------------------------------------------------------ 2. UI-created jobs emit job.created first
def test_ui_created_job_emits_job_created_once_before_truck_assigned(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _client(db)
    _ship(tc, h["ops"], "UI-1", origin="Pune", dest="Bhiwandi", containerNo="CSQU3054383")
    free = [t["id"] for t in tc.get("/trucks", headers=h["ops"]).json() if t["status"] == "Available"]
    assert len(free) >= 2
    assert tc.post("/shipments/UI-1/assign", headers=h["ops"], json={"truck_id": free[0]}).status_code == 200
    jr = _job_ref(db, "UI-1")
    assert [e.event_type for e in _events(db, jr)] == ["job.created", "truck.assigned"]
    # reassignment (UI and API routes) never produces a second job.created
    assert tc.post("/shipments/UI-1/assign", headers=h["ops"], json={"truck_id": free[1]}).status_code == 200
    assert tc.post("/jobs/UI-1/assign-truck", headers=h["ops"], json={"truck_id": free[0]}).status_code == 200
    types = [e.event_type for e in _events(db, jr)]
    assert types.count("job.created") == 1 and types.count("truck.assigned") == 3 and types[0] == "job.created"
    created = _events(db, jr)[0]
    assert created.status == "pending" and created.payload["data"]["job_ref"] == jr
    assert created.payload["data"]["container_no"] == "CSQU3054383"
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    dispatch_outbox_events(db)
    order = [json.loads(c[1])["event_type"] for c in rec.calls if json.loads(c[1])["job_ref"] == jr]
    assert order == ["job.created", "truck.assigned", "truck.assigned", "truck.assigned"]


def test_ui_job_missing_required_fields_is_held_not_invented_and_recoverable(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)  # these jobs were created in the UI without origin/destination
    _client(db)
    jr = _job_ref(db, "DRV-A")
    created = _events(db, jr)[0]
    assert created.event_type == "job.created" and created.status == "not_synced"
    assert "origin" in (created.last_error or "") and "destination" in (created.last_error or "")
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    r = tc.post(f"/admin/outbox/{created.event_id}/replay", headers=h["adm"], json={"supply": {"origin": "Pune", "destination": "Bhiwandi"}})
    assert r.status_code == 200, r.text
    first = json.loads(rec.calls[0][1])
    assert first["event_type"] == "job.created" and first["event_id"] == str(created.event_id)
    assert first["data"]["origin"] == "Pune" and first["data"]["destination"] == "Bhiwandi"


def test_bulk_import_and_api_jobs_emit_one_job_created_each(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    ops = _setup(tc)["ops"]
    items = [{"ref": f"BLK-{i}", "cust": "Co", "type": "Import", "status": "Documentation", "port": "JNPT"} for i in range(3)]
    key = {"Idempotency-Key": "bulk-1"}
    assert tc.post("/shipments/bulk", headers={**ops, **key}, json={"shipments": items}).status_code in (200, 201)
    assert tc.post("/shipments/bulk", headers={**ops, **key}, json={"shipments": items}).status_code in (200, 201)  # replay
    api = tc.post("/jobs", headers={**ops, "Idempotency-Key": "api-1"}, json={"customer_name": "Acme", "origin": "A", "destination": "B", "truck_type": "Box truck"})
    assert tc.post("/jobs", headers={**ops, "Idempotency-Key": "api-1"}, json={"customer_name": "Acme", "origin": "A", "destination": "B", "truck_type": "Box truck"}).status_code == api.status_code
    for ref in ("BLK-0", "BLK-1", "BLK-2"):
        assert [e.event_type for e in _events(db, _job_ref(db, ref))] == ["job.created"]
    assert [e.event_type for e in _events(db, api.json()["job_ref"])] == ["job.created"]
    jc = [e for e in _events(db) if e.event_type == "job.created"]
    assert len({e.job_ref for e in jc}) == len(jc)  # one per job across the whole outbox


def test_job_without_job_created_gets_it_before_its_first_assignment(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    ops = _setup(tc)["ops"]
    _ship(tc, ops, "OLD-1")
    for e in _events(db, _job_ref(db, "OLD-1")):
        db.delete(e)  # a job created before this rule existed
    db.commit()
    free = next(t["id"] for t in tc.get("/trucks", headers=ops).json() if t["status"] == "Available")
    assert tc.post("/shipments/OLD-1/assign", headers=ops, json={"truck_id": free}).status_code == 200
    assert [e.event_type for e in _events(db, _job_ref(db, "OLD-1"))] == ["job.created", "truck.assigned"]


# ------------------------------------------------------------ 3. 4xx isolation and 429
def test_permanent_4xx_affects_only_its_own_event(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _client(db)
    j1, j2 = "JOB-2026-000701", "JOB-2026-000702"
    c1 = _ev(db, "job.created", j1)
    e1a = _ev(db, "truck.assigned", j1, {"job_ref": j1, "truck_id": "t", "truck_name": "n", "truck_class": "c"})
    e1b = _ev(db, "road_leg.delayed", j1, {"reason": "traffic"})
    e2 = _ev(db, "job.created", j2)
    sent: list[tuple[str, str]] = []

    def post(url: str, body: bytes, headers: dict[str, str]) -> None:
        d = json.loads(body)
        if d["job_ref"] == j1 and d["event_type"] == "truck.assigned":
            raise _status_error(422)
        sent.append((d["job_ref"], d["event_type"]))

    monkeypatch.setattr(outbox_svc, "_post", post)
    assert dispatch_outbox_events(db) == 2  # both job.created delivered; the 422 parks only truck.assigned
    db.expire_all()
    assert db.get(OutboxEvent, c1.id).status == "delivered"  # type: ignore[union-attr]
    assert db.get(OutboxEvent, e1a.id).status == "dead_letter" and "Rejected by Maritera" in (db.get(OutboxEvent, e1a.id).last_error or "")  # type: ignore[union-attr]
    assert db.get(OutboxEvent, e2.id).status == "delivered"  # type: ignore[union-attr]
    assert db.get(OutboxEvent, e1b.id).status in ("pending", "delivered")  # type: ignore[union-attr]
    dispatch_outbox_events(db)
    assert db.get(OutboxEvent, e1b.id).status == "delivered"  # the rest of job 1 is not stuck behind the parked event  # type: ignore[union-attr]
    assert (j2, "job.created") in sent and (j1, "road_leg.delayed") in sent
    assert db.get(OutboxEvent, e1a.id).payload["event_id"] == str(e1a.event_id)  # type: ignore[union-attr]


def test_429_honours_retry_after_and_is_not_a_failure(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _client(db)
    j1, j2 = "JOB-2026-000711", "JOB-2026-000712"
    e1 = _ev(db, "job.created", j1)
    e2 = _ev(db, "job.created", j2)
    limited = {"on": True}
    sent: list[str] = []

    def post(url: str, body: bytes, headers: dict[str, str]) -> None:
        d = json.loads(body)
        if limited["on"] and d["job_ref"] == j1:
            raise _status_error(429, {"Retry-After": "120"})
        sent.append(d["job_ref"])

    monkeypatch.setattr(outbox_svc, "_post", post)
    dispatch_outbox_events(db)
    db.expire_all()
    first = db.get(OutboxEvent, e1.id)
    assert first is not None and first.status == "pending" and first.attempts == 0  # no failure counted
    wait = (_aware(first.next_attempt_at) - datetime.now(UTC)).total_seconds()
    assert 100 < wait <= 121 and "429" in (first.last_error or "")
    assert dispatch_outbox_events(db) == 1 and sent == [j2]  # unrelated job goes next tick; the limited one waits
    assert dispatch_outbox_events(db) == 0 and sent == [j2]  # not retried before Retry-After
    limited["on"] = False
    first = db.get(OutboxEvent, e1.id)
    assert first is not None
    first.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert dispatch_outbox_events(db) == 1 and sent == [j2, j1]
    assert db.get(OutboxEvent, e2.id).status == "delivered"  # type: ignore[union-attr]


def test_retry_after_parsing() -> None:
    assert parse_retry_after("7") == 7.0 and parse_retry_after(None) == 30.0 and parse_retry_after("junk") == 30.0
    assert parse_retry_after("999999") == 3600.0 and parse_retry_after("0") == 1.0
    assert 50 < parse_retry_after(format_datetime(datetime.now(UTC) + timedelta(seconds=60), usegmt=True)) <= 61


def test_transient_errors_and_auth_errors_keep_their_behaviour(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _client(db)
    j1, j2 = "JOB-2026-000721", "JOB-2026-000722"
    e1 = _ev(db, "job.created", j1)
    e2 = _ev(db, "job.created", j2)
    mode = {"v": "503"}

    def post(url: str, body: bytes, headers: dict[str, str]) -> None:
        if mode["v"] == "503":
            raise _status_error(503)
        if mode["v"] == "401":
            raise _status_error(401)
        raise TimeoutError("read timed out")

    monkeypatch.setattr(outbox_svc, "_post", post)
    for m in ("503", "timeout"):
        mode["v"] = m
        e1.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
        assert dispatch_outbox_events(db) == 0
        db.expire_all()
        assert e1.status == "pending" and e1.attempts >= 1 and e2.attempts == 0  # receiver down: tick stops
    before = e1.attempts
    mode["v"] = "401"
    e1.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    dispatch_outbox_events(db)
    db.expire_all()
    assert e1.status == "pending" and e1.attempts == before and e2.attempts == 0  # credentials problem: nothing burned


# ------------------------------------------------------------ 4. per-job ordering across workers
@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="needs PostgreSQL row/advisory locks")
def test_two_workers_never_reorder_events_of_one_job(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _client(db)
    j1, j2 = "JOB-2026-000731", "JOB-2026-000732"
    _ev(db, "job.created", j1)
    started, gate = threading.Event(), threading.Event()
    log: list[tuple[str, str, str]] = []
    mu = threading.Lock()

    def post(url: str, body: bytes, headers: dict[str, str]) -> None:
        d = json.loads(body)
        who = threading.current_thread().name
        if who == "A" and d["event_type"] == "job.created" and d["job_ref"] == j1 and not started.is_set():
            started.set()
            assert gate.wait(20)
        with mu:
            log.append((who, d["job_ref"], d["event_type"]))

    monkeypatch.setattr(outbox_svc, "_post", post)
    Local = sessionmaker(bind=db.get_bind(), autoflush=False)

    def worker_a() -> None:
        s = Local()
        try:
            dispatch_outbox_events(s)
        finally:
            s.close()

    ta = threading.Thread(target=worker_a, name="A")
    ta.start()
    assert started.wait(20)  # A holds job.created of job 1 in flight
    _ev(db, "truck.assigned", j1, {"job_ref": j1, "truck_id": "t", "truck_name": "n", "truck_class": "c"})
    _ev(db, "job.created", j2)  # an unrelated job appears meanwhile
    b = Local()
    try:
        threading.current_thread().name = "B"
        assert dispatch_outbox_events(b) == 1  # only the unrelated job is delivered
    finally:
        threading.current_thread().name = "MainThread"
        b.close()
    assert [(w, j) for w, j, _t in log] == [("B", j2)]  # job 1's later event did not overtake the in-flight one
    gate.set()
    ta.join(30)
    c = Local()
    try:
        dispatch_outbox_events(c)
    finally:
        c.close()
    order = [t for _w, j, t in log if j == j1]
    assert order == ["job.created", "truck.assigned"]


def test_crash_after_send_before_commit_resends_same_event(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _client(db)
    job = "JOB-2026-000741"
    e = _ev(db, "job.created", job)
    seen: list[tuple[str, str]] = []

    def post(url: str, body: bytes, headers: dict[str, str]) -> None:
        seen.append((json.loads(body)["event_id"], headers["Idempotency-Key"]))

    monkeypatch.setattr(outbox_svc, "_post", post)
    real_commit = db.commit

    def boom() -> None:
        raise RuntimeError("worker killed")

    monkeypatch.setattr(db, "commit", boom)
    with pytest.raises(RuntimeError):
        dispatch_outbox_events(db)
    monkeypatch.setattr(db, "commit", real_commit)
    db.rollback()
    db.expire_all()
    assert db.get(OutboxEvent, e.id).status == "pending"  # type: ignore[union-attr]
    assert dispatch_outbox_events(db) == 1  # lock gone with the dead worker: not stuck
    assert len(seen) == 2 and seen[0] == seen[1] == (str(e.event_id), str(e.event_id))  # same id: receiver dedupes


# ------------------------------------------------------------ 5. POD only for clean scanned documents
def _pod_events(db: Session) -> list[OutboxEvent]:
    return [e for e in _events(db) if e.event_type == "pod.uploaded"]


def test_unscanned_pod_emits_nothing_and_manual_pod_needs_a_clean_document(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)  # scan mode disabled: documents are stored 'unscanned'
    r = _up(tc, h["a"], kind="Proof of delivery")
    assert r.status_code == 201 and r.json()["scanStatus"] == "unscanned"  # type: ignore[attr-defined]
    assert _pod_events(db) == []
    man = tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": "pod.uploaded", "payload": {"document_id": str(uuid.uuid4()), "filename": "fake.pdf"}})
    assert man.status_code == 409 and man.json()["code"] == "pod_document_required"
    assert tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": "pod.uploaded"}).status_code == 409
    assert _pod_events(db) == []


def test_clean_pod_emits_once_and_manual_event_is_idempotent(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _scan(monkeypatch, "clean")
    r = _up(tc, h["a"], kind="Proof of delivery")
    assert r.status_code == 201 and r.json()["scanStatus"] == "clean"  # type: ignore[attr-defined]
    doc_id = r.json()["id"]  # type: ignore[attr-defined]
    assert len(_pod_events(db)) == 1
    assert tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": "pod.uploaded", "payload": {"document_id": doc_id}}).status_code == 201
    assert tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": "pod.uploaded"}).status_code == 201
    assert len(_pod_events(db)) == 1  # already announced: no duplicate
    assert _pod_events(db)[0].payload["data"]["document_id"] == doc_id
    # a document of another job cannot back this job's POD
    other = tc.post("/jobs/DRV-B/events", headers=h["ops"], json={"type": "pod.uploaded", "payload": {"document_id": doc_id}})
    assert other.status_code == 409


def test_quarantined_infected_and_deleted_documents_never_emit_pod(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    sc = _scan(monkeypatch, "error")
    r = _up(tc, h["a"], kind="Proof of delivery")
    assert r.json()["scanStatus"] == "pending"  # type: ignore[attr-defined]
    assert _pod_events(db) == []
    assert tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": "pod.uploaded"}).status_code == 409
    sc.verdict = "infected"
    bad = _up(tc, h["a"], kind="Proof of delivery", data=PDF + b" other")
    assert bad.status_code >= 400
    assert _pod_events(db) == []
    # clean document that is then deleted: manual events refused, nothing was ever announced twice
    sc.verdict = "clean"
    ok = _up(tc, h["b"], ref="DRV-B", kind="Proof of delivery", data=PDF + b" B")
    assert ok.status_code == 201 and len(_pod_events(db)) == 1
    doc = db.get(Document, uuid.UUID(ok.json()["id"]))  # type: ignore[attr-defined]
    assert doc is not None
    doc.deleted_at = datetime.now(UTC)
    db.commit()
    assert tc.post("/jobs/DRV-B/events", headers=h["ops"], json={"type": "pod.uploaded"}).status_code == 409
    assert doc_svc.pod_eligible(doc, db.get(Shipment, doc.shipment_id)) is False


# ------------------------------------------------------------ 6. inbound events cannot reopen a cancelled job
@pytest.mark.parametrize("etype", ["shipment.held", "shipment.customs_cleared", "container.released"])
def test_inbound_events_cannot_reopen_a_cancelled_job(client: tuple[TestClient, Session], etype: str) -> None:
    tc, db = client
    h = _setup(tc)
    _ship(tc, h["ops"], "CAN-9")
    assert tc.post("/shipments/CAN-9/cancel", headers=h["ops"], json={"reason": "Cargo not ready"}).status_code == 200
    jr = _job_ref(db, "CAN-9")
    eid = str(uuid.uuid4())
    out = handle_inbound_fortline_event(db, {"event_id": eid, "event_type": etype, "job_ref": jr, "data": {"container_no": "CSQU3054383"}, "occurred_at": datetime.now(UTC).isoformat()})
    assert out["status"] == "ignored"
    db.expire_all()
    sh = db.scalar(select(Shipment).where(Shipment.ref == "CAN-9"))
    assert sh is not None and sh.status == "Cancelled" and sh.cancel_reason == "Cargo not ready"
    inbound = db.scalar(select(InboundEvent).where(InboundEvent.event_id == uuid.UUID(eid)))
    assert inbound is not None and inbound.status == "ignored" and "cancelled" in (inbound.error or "")
    assert not list(db.scalars(select(PickupRequest).where(PickupRequest.job_ref == jr, PickupRequest.status == "pending")))
    # a replay of the same event id is a no-op as well
    assert handle_inbound_fortline_event(db, {"event_id": eid, "event_type": etype, "job_ref": jr, "data": {}})["status"] == "deduplicated"


# ------------------------------------------------------------ blocker 1: job.created gates the job's later events
def test_blocked_job_created_holds_the_jobs_events_and_replay_releases_them_in_order(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _client(db)
    jr = _job_ref(db, "DRV-A")  # UI job without origin/destination: job.created is not_synced
    other = _ev(db, "job.created", "JOB-2026-000801")  # unrelated, complete job
    assert tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": "truck.departed_pickup", "payload": {"container_no": "CSQU3054383", "location": {"lat": 19.0, "lng": 72.8}}}).status_code == 201
    mine = _events(db, jr)
    created = mine[0]
    assert created.event_type == "job.created" and created.status == "not_synced"
    later = [e for e in mine[1:] if e.status == "pending"]
    assert [e.event_type for e in later] == ["truck.assigned", "truck.departed_pickup"]
    snapshot = {e.id: (str(e.event_id), json.dumps(e.payload, sort_keys=True), e.created_at) for e in mine}
    sent: list[tuple[str, str, str]] = []

    def post(url: str, body: bytes, headers: dict[str, str]) -> None:
        d = json.loads(body)
        sent.append((d["job_ref"], d["event_type"], headers["Idempotency-Key"]))

    monkeypatch.setattr(outbox_svc, "_post", post)
    for _ in range(3):
        dispatch_outbox_events(db)
    assert [s for s in sent if s[0] == jr] == []  # nothing of the blocked job was delivered
    assert ("JOB-2026-000801", "job.created", str(other.event_id)) in sent  # unrelated job still syncs
    assert all(e.status == "pending" and e.attempts == 0 for e in _events(db, jr)[1:])
    # admin supplies the real values and replays job.created: the rest follow, in order, same ids
    r = tc.post(f"/admin/outbox/{created.event_id}/replay", headers=h["adm"], json={"supply": {"origin": "Pune", "destination": "Bhiwandi"}})
    assert r.status_code == 200, r.text
    got = [s for s in sent if s[0] == jr]
    assert [g[1] for g in got] == ["job.created", "truck.assigned", "truck.departed_pickup"]
    after = _events(db, jr)
    assert [(str(e.event_id), e.status) for e in after] == [(snapshot[e.id][0], "delivered") for e in after]
    assert [g[2] for g in got] == [str(e.event_id) for e in after]  # Idempotency-Key is still the event id
    for e in after[1:]:
        assert json.dumps(e.payload, sort_keys=True) == snapshot[e.id][1] and e.created_at == snapshot[e.id][2]
    assert len(after) == len(mine)  # no new rows


def test_dead_lettered_job_created_also_holds_later_events(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _client(db)
    j = "JOB-2026-000811"
    c = _ev(db, "job.created", j)
    _ev(db, "truck.assigned", j, {"job_ref": j, "truck_id": "t", "truck_name": "n", "truck_class": "c"})
    c.status = "dead_letter"
    db.commit()
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    assert dispatch_outbox_events(db) == 0 and rec.calls == []


# ------------------------------------------------------------ blocker 2: recipient info through admin replay
def test_recipient_replay_supplies_fields_without_duplicates(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _client(db)
    sent: list[dict] = []  # type: ignore[type-arg]
    monkeypatch.setattr(outbox_svc, "_post", lambda url, body, headers: sent.append(json.loads(body)))
    jr = _job_ref(db, "DRV-A")
    created = _events(db, jr)[0]
    assert tc.post(f"/admin/outbox/{created.event_id}/replay", headers=h["adm"], json={"supply": {"origin": "Pune", "destination": "Bhiwandi"}}).status_code == 200
    for t in ("truck.arrived_consignee", "delivery.completed"):
        assert tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": t}).status_code == 201
    dispatch_outbox_events(db)
    assert not [d for d in sent if d["event_type"] in ("truck.arrived_consignee", "delivery.completed")]
    rows = {e.event_type: e for e in _events(db, jr)}
    ids = {t: str(rows[t].event_id) for t in ("truck.arrived_consignee", "delivery.completed")}
    for t, field, value in (("truck.arrived_consignee", "consignee_address", "Plot 4, Bhiwandi"), ("delivery.completed", "received_by", "R. Mehta")):
        assert rows[t].status == "not_synced" and field in (rows[t].last_error or "") and field not in rows[t].payload["data"]
        assert tc.post(f"/admin/outbox/{ids[t]}/replay", headers=h["adm"], json={"supply": {field: "  "}}).status_code == 422  # blank is not genuine
        assert tc.post(f"/admin/outbox/{ids[t]}/replay", headers=h["adm"], json={"supply": {field: value}}).status_code == 200
        # a second replay carrying values is refused and nothing is re-sent
        assert tc.post(f"/admin/outbox/{ids[t]}/replay", headers=h["adm"], json={"supply": {field: "Someone else"}}).status_code == 409
    done = [d for d in sent if d["event_type"] in ("truck.arrived_consignee", "delivery.completed")]
    assert sorted(d["event_id"] for d in done) == sorted(ids.values())  # each delivered exactly once, original ids
    assert {d["event_type"]: d["data"].get("received_by") or d["data"].get("consignee_address") for d in done} == {
        "truck.arrived_consignee": "Plot 4, Bhiwandi", "delivery.completed": "R. Mehta"}
    assert len([e for e in _events(db, jr) if e.event_type == "delivery.completed"]) == 1
    for t in ids:
        a = db.scalar(select(AuditLog).where(AuditLog.action == "outbox.replay", AuditLog.entity_id == ids[t], AuditLog.after["supplied_fields"].isnot(None)))  # type: ignore[arg-type]
        assert a is not None and a.after["original_reason"]  # type: ignore[index]


# ------------------------------------------------------------ admin supplies origin/destination for a held job.created
def test_admin_supply_of_origin_and_destination_workflow(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _client(db)
    jr = _job_ref(db, "DRV-A")
    other = _job_ref(db, "DRV-B")
    sent: list[tuple[str, str, str]] = []
    mode = {"fail": False}

    def post(url: str, body: bytes, headers: dict[str, str]) -> None:
        d = json.loads(body)
        if mode["fail"] and d["job_ref"] == jr:
            raise _status_error(422)
        sent.append((d["job_ref"], d["event_type"], headers["Idempotency-Key"]))

    monkeypatch.setattr(outbox_svc, "_post", post)
    before = _events(db, jr)
    created = before[0]
    assert created.status == "not_synced" and before[1].event_type == "truck.assigned" and before[1].status == "pending"
    snap = {e.id: (str(e.event_id), json.dumps(e.payload, sort_keys=True), e.created_at) for e in before}
    rp = f"/admin/outbox/{created.event_id}/replay"
    # only an admin may do it
    assert tc.post(rp, headers=h["ops"], json={"supply": {"origin": "Pune", "destination": "Bhiwandi"}}).status_code in (401, 403)
    bad = [
        {"origin": "   ", "destination": "Bhiwandi"},          # blank
        {"origin": "Pu\nne", "destination": "Bhiwandi"},        # control character
        {"origin": "x" * 300, "destination": "Bhiwandi"},       # too long
        {"origin": "Pune", "destination": "Bhiwandi", "customer_name": "Other Co"},  # already populated
        {"origin": "Pune", "destination": "Bhiwandi", "port": "ELSEWHERE"},          # already populated
        {"origin": "Pune", "destination": "Bhiwandi", "job_ref": "JOB-2026-999999"},  # identity field
    ]
    for payload in bad:
        assert tc.post(rp, headers=h["adm"], json={"supply": payload}).status_code == 422, payload
    # partial supply cannot be sent: refused, nothing stored, nothing released
    assert tc.post(rp, headers=h["adm"], json={"supply": {"origin": "Pune"}}).status_code == 409
    assert tc.post(rp, headers=h["adm"]).status_code == 409
    dispatch_outbox_events(db)
    assert [s for s in sent if s[0] == jr] == []
    now = _events(db, jr)
    assert now[0].status == "not_synced" and not now[0].payload["data"].get("origin")
    assert all(snap[e.id][1] == json.dumps(e.payload, sort_keys=True) for e in now)
    # a replay that Maritera rejects does not release the waiting events
    mode["fail"] = True
    assert tc.post(rp, headers=h["adm"], json={"supply": {"origin": "Pune", "destination": "Bhiwandi"}}).status_code == 200
    dispatch_outbox_events(db)
    rows = _events(db, jr)
    assert rows[0].status == "dead_letter" and [e.status for e in rows[1:]] == ["pending"] * (len(rows) - 1)
    assert [s for s in sent if s[0] == jr] == []
    # real replay after the receiver accepts: creation first, then the waiting events in order
    mode["fail"] = False
    assert tc.post(rp, headers=h["adm"]).status_code == 200  # data already supplied, only resend
    got = [s for s in sent if s[0] == jr]
    after = _events(db, jr)
    assert [g[1] for g in got] == ["job.created"] + [e.event_type for e in before[1:]]
    assert [g[2] for g in got] == [str(e.event_id) for e in after]
    assert all(e.status == "delivered" for e in after)
    assert after[0].payload["data"]["origin"] == "Pune" and after[0].payload["data"]["destination"] == "Bhiwandi"
    assert after[0].payload["data"]["customer_name"] == before[0].payload["data"]["customer_name"]
    for e in after[1:]:
        assert json.dumps(e.payload, sort_keys=True) == snap[e.id][1] and e.created_at == snap[e.id][2]
    assert len(after) == len(before)
    # a repeat replay with new values is refused and nothing is sent twice
    n = len(sent)
    assert tc.post(rp, headers=h["adm"], json={"supply": {"origin": "Mumbai"}}).status_code == 409
    assert len(sent) == n
    assert [e.event_id for e in after] == [e.event_id for e in _events(db, jr)]
    # unrelated job: its held creation was not touched by any of this
    o = _events(db, other)
    assert o[0].status == "not_synced" and not [s for s in sent if s[0] == other]
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "outbox.replay", AuditLog.entity_id == str(created.event_id), AuditLog.after["supplied_fields"].isnot(None)))  # type: ignore[arg-type]
    assert audit is not None and audit.after["supplied_fields"] == ["destination", "origin"] and not audit.after["original_data"].get("origin")  # type: ignore[index]


def test_unrelated_job_keeps_syncing_while_another_is_held(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _client(db)
    _ship(tc, h["ops"], "FULL-1", origin="Pune", dest="Bhiwandi")
    free = next(t["id"] for t in tc.get("/trucks", headers=h["ops"]).json() if t["status"] == "Available")
    assert tc.post("/shipments/FULL-1/assign", headers=h["ops"], json={"truck_id": free}).status_code == 200
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    dispatch_outbox_events(db)
    refs = [json.loads(c[1])["job_ref"] for c in rec.calls]
    types = [json.loads(c[1])["event_type"] for c in rec.calls if json.loads(c[1])["job_ref"] == _job_ref(db, "FULL-1")]
    assert types == ["job.created", "truck.assigned"]
    assert _job_ref(db, "DRV-A") not in refs and _job_ref(db, "DRV-B") not in refs
