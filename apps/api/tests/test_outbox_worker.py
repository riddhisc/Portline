"""Outbox worker: configured webhook key, no silent loss, backoff, dead-letter, scheduling, CLI."""

import hashlib
import hmac
import time
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import cli
from app.core.config import get_settings
from app.db.session import reset_engine
from app.models.core import ApiClient, OutboxEvent
from app.services import outbox as outbox_svc
from app.services.outbox import dispatch_outbox_events, enqueue_outbox_event
from app.services.security_hmac import generate_credentials, hash_key

WEBHOOK_KEY = "pl_whk_test_key_for_fortline_0123456789"


def _client(db: Session, *, key: str = WEBHOOK_KEY, active: bool = True, name: str = "fortline") -> ApiClient:
    api_key, in_sec, wh_sec = generate_credentials()
    c = ApiClient(
        name=name,
        api_key_hash=hash_key(api_key),
        inbound_secret=in_sec,
        webhook_url="http://fortline.test/api/integrations/portline/events",
        webhook_secret=wh_sec,
        webhook_api_key=key,
        scopes=["jobs:read"],
        active=active,
    )
    db.add(c)
    db.commit()
    return c


def _event(db: Session) -> OutboxEvent:
    ev = enqueue_outbox_event(
        db, "job.created", "JOB-2026-000999",
        {"job_ref": "JOB-2026-000999", "customer_name": "Test", "type": "Import", "origin": "A", "destination": "B", "port": "JNPT"},
    )
    db.commit()
    return ev


class _Recorder:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[tuple[str, bytes, dict[str, str]]] = []
        self.fail = fail

    def __call__(self, url: str, body: bytes, headers: dict[str, str]) -> None:
        self.calls.append((url, body, headers))
        if self.fail:
            raise RuntimeError("connection refused")


def test_worker_sends_configured_key_never_hardcoded_outbound(
    client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    _tc, db = client
    c = _client(db)
    ev = _event(db)
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)

    assert dispatch_outbox_events(db) == 1

    assert len(rec.calls) == 1
    url, body, headers = rec.calls[0]
    assert url == c.webhook_url
    assert headers["X-Api-Key"] == WEBHOOK_KEY
    assert headers["X-Api-Key"] != "outbound"
    assert headers["Idempotency-Key"] == str(ev.event_id)
    # Signature verifies over the raw body bytes with the client's webhook secret
    parts = dict(p.split("=", 1) for p in headers["X-Signature"].split(","))
    expected = hmac.new(
        c.webhook_secret.encode(), f"{parts['t']}.".encode() + body, hashlib.sha256
    ).hexdigest()
    assert hmac.compare_digest(expected, parts["v1"])

    db.refresh(ev)
    assert ev.status == "delivered"
    assert ev.delivered_at is not None
    assert ev.attempts == 1
    assert ev.last_error is None


def test_missing_webhook_key_refuses_delivery_and_keeps_event(
    client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    _tc, db = client
    _client(db, key="")
    ev = _event(db)
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)

    assert dispatch_outbox_events(db) == 0

    assert rec.calls == [], "must not send anything (and never 'outbound') without a key"
    db.refresh(ev)
    assert ev.status == "pending"
    assert ev.attempts == 0, "a config problem must not burn delivery attempts"
    assert ev.last_error and "webhook_api_key" in ev.last_error
    next_at = ev.next_attempt_at if ev.next_attempt_at.tzinfo else ev.next_attempt_at.replace(tzinfo=UTC)
    assert next_at > datetime.now(UTC)


def test_no_subscriber_keeps_event_instead_of_marking_delivered(
    client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    _tc, db = client
    ev = _event(db)
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)

    assert dispatch_outbox_events(db) == 0

    db.refresh(ev)
    assert ev.status == "pending"
    assert ev.delivered_at is None
    assert rec.calls == []


def test_inactive_client_is_not_used(
    client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    _tc, db = client
    _client(db, active=False)
    ev = _event(db)
    rec = _Recorder()
    monkeypatch.setattr(outbox_svc, "_post", rec)
    dispatch_outbox_events(db)
    assert rec.calls == []
    db.refresh(ev)
    assert ev.status == "pending"


def test_failures_back_off_then_dead_letter_and_replay_recovers(
    client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    _tc, db = client
    _client(db)
    ev = _event(db)
    rec = _Recorder(fail=True)
    monkeypatch.setattr(outbox_svc, "_post", rec)
    max_attempts = get_settings().outbox_max_attempts

    for attempt in range(1, max_attempts + 1):
        ev.next_attempt_at = datetime.now(UTC)  # make due
        db.commit()
        assert dispatch_outbox_events(db) == 0
        db.refresh(ev)
        assert ev.attempts == attempt
        assert ev.last_error and "connection refused" in ev.last_error
        if attempt < max_attempts:
            assert ev.status == "pending"
            nxt = ev.next_attempt_at if ev.next_attempt_at.tzinfo else ev.next_attempt_at.replace(tzinfo=UTC)
            assert nxt > datetime.now(UTC), "backoff must schedule the retry in the future"

    assert ev.status == "dead_letter"

    # A dead-lettered event is not picked up again by the worker
    before = len(rec.calls)
    dispatch_outbox_events(db)
    assert len(rec.calls) == before

    # Replay (admin action) resets it and delivery succeeds once the receiver is back
    ev.status, ev.attempts, ev.last_error = "pending", 0, None
    ev.next_attempt_at = datetime.now(UTC)
    db.commit()
    monkeypatch.setattr(outbox_svc, "_post", _Recorder())
    assert dispatch_outbox_events(db) == 1
    db.refresh(ev)
    assert ev.status == "delivered"


def test_backoff_grows_and_has_jitter() -> None:
    values = [outbox_svc.backoff_seconds(n) for n in (1, 2, 3, 4)]
    assert values[0] < values[1] < values[2] < values[3]
    assert 3.2 <= outbox_svc.backoff_seconds(1) <= 4.8  # 4s +/- 20%


def test_rotate_does_not_change_webhook_api_key(
    client: tuple[TestClient, Session],
) -> None:
    tc, db = client
    c = _client(db)
    token = tc.post(
        "/api/auth/login", json={"email": "admin@portline.demo", "password": "AdminDemo!2026"}
    ).json()["access_token"]
    res = tc.post(
        f"/api/admin/clients/{c.id}/rotate", headers={"Authorization": f"Bearer {token}"}
    )
    assert res.status_code == 200
    assert "webhook_api_key" not in res.json(), "response schema must stay unchanged (frozen contract)"
    db.refresh(c)
    assert c.webhook_api_key == WEBHOOK_KEY


def test_cli_sets_and_generates_webhook_key(
    client: tuple[TestClient, Session], capsys: pytest.CaptureFixture[str]
) -> None:
    _tc, db = client
    c = _client(db, key="")
    reset_engine()
    try:
        assert cli.main(["webhook-key", "--client", "fortline", "--key", "k" * 20]) == 0
        db.refresh(c)
        assert c.webhook_api_key == "k" * 20

        assert cli.main(["webhook-key", "--client", "fortline", "--generate"]) == 0
        db.refresh(c)
        assert c.webhook_api_key.startswith("pl_whk_") and len(c.webhook_api_key) > 30

        assert cli.main(["webhook-key", "--client", "fortline", "--key", "short"]) == 2
        with pytest.raises(SystemExit):
            cli.main(["webhook-key", "--client", "does-not-exist", "--generate"])

        assert cli.main(["webhook-url", "--client", "fortline", "--url", "http://x/y"]) == 0
        db.refresh(c)
        assert c.webhook_url == "http://x/y"
    finally:
        reset_engine()
    capsys.readouterr()


def test_seed_uses_environment_key_and_url(
    client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.seed import seed_sahyadri_jobs

    _tc, db = client
    monkeypatch.setenv("FORTLINE_WEBHOOK_API_KEY", "env-provided-fortline-key-0123456789")
    monkeypatch.setenv("FORTLINE_WEBHOOK_URL", "http://host.docker.internal:8002/api/integrations/portline/events")
    get_settings.cache_clear()
    monkeypatch.setattr(outbox_svc, "_post", _Recorder())
    seed_sahyadri_jobs(db)
    c = db.scalar(select(ApiClient).where(ApiClient.name == "fortline"))
    assert c is not None
    assert c.webhook_api_key == "env-provided-fortline-key-0123456789"
    assert c.webhook_url.endswith(":8002/api/integrations/portline/events")
    # all seeded events were delivered with the configured key
    assert db.scalar(select(OutboxEvent).where(OutboxEvent.status == "pending")) is None


def test_background_worker_runs_automatically_when_enabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    import app.main as main_mod

    calls: list[float] = []
    monkeypatch.setenv("OUTBOX_WORKER_ENABLED", "true")
    monkeypatch.setenv("OUTBOX_WORKER_INTERVAL_SECONDS", "1")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'w.db'}")
    get_settings.cache_clear()
    monkeypatch.setattr(main_mod, "run_outbox_tick", lambda: calls.append(time.time()) or 0)

    app = main_mod.create_app()
    with TestClient(app):
        deadline = time.time() + 4
        while len(calls) < 2 and time.time() < deadline:
            time.sleep(0.1)
    get_settings.cache_clear()
    assert len(calls) >= 2, "worker should tick repeatedly without any manual call"


def test_background_worker_is_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OUTBOX_WORKER_ENABLED", raising=False)
    get_settings.cache_clear()
    assert get_settings().outbox_worker_enabled is False
    get_settings.cache_clear()


def test_envelope_ids_are_unique_uuids(client: tuple[TestClient, Session]) -> None:
    _tc, db = client
    a, b = _event(db), _event(db)
    assert a.event_id != b.event_id
    uuid.UUID(str(a.payload["event_id"]))
