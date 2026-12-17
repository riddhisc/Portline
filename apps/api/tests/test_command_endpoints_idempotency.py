from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.core import AssignmentHistory, CommandIdempotency
from app.services.jobs import check_and_store_idempotency


def _login(tc: TestClient) -> dict[str, str]:
    r = tc.post("/auth/login", json={"email": "ops@portline.demo", "password": "OpsDemo!2026"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _ship(tc: TestClient, h: dict[str, str], ref: str) -> None:
    assert tc.post("/shipments", headers=h, json={"ref": ref, "cust": "Co", "type": "Import", "status": "Documentation", "port": "JNPT"}).status_code == 201


def test_assign_with_same_key_runs_once_and_replays(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _login(tc)
    _ship(tc, h, "IDEM-1")
    hk = {**h, "Idempotency-Key": "assign-key-1"}
    first = tc.post("/shipments/IDEM-1/assign", headers=hk, json={"truck_id": "s1"})
    again = tc.post("/shipments/IDEM-1/assign", headers=hk, json={"truck_id": "s1"})
    assert first.status_code == 200 and again.status_code == 200 and first.json() == again.json()
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(AssignmentHistory).where(AssignmentHistory.ref == "IDEM-1")) == 1
    # Same key, different body: rejected rather than silently replayed.
    bad = tc.post("/shipments/IDEM-1/assign", headers=hk, json={"truck_id": "s6"})
    assert bad.status_code == 409 and bad.json()["code"] == "idempotency_conflict"
    # Same key on a different endpoint is also a mismatch.
    other = tc.post("/trucks/s1/release", headers=hk)
    assert other.status_code == 409


def test_failed_command_does_not_burn_the_key(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _login(tc)
    _ship(tc, h, "IDEM-2")
    hk = {**h, "Idempotency-Key": "retry-key"}
    assert tc.post("/shipments/IDEM-2/assign", headers=hk, json={"truck_id": "s4"}).status_code == 400  # maintenance
    db.expire_all()
    assert db.scalar(select(CommandIdempotency).where(CommandIdempotency.key == "retry-key")) is None
    assert tc.post("/shipments/IDEM-2/assign", headers=hk, json={"truck_id": "s1"}).status_code == 200  # retry works


def test_status_and_release_are_idempotent(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _login(tc)
    _ship(tc, h, "IDEM-3")
    assert tc.post("/shipments/IDEM-3/assign", headers=h, json={"truck_id": "s6"}).status_code == 200
    rk = {**h, "Idempotency-Key": "rel-1"}
    a = tc.post("/shipments/IDEM-3/release", headers=rk)
    b = tc.post("/shipments/IDEM-3/release", headers=rk)
    assert a.status_code == b.status_code == 200 and a.json() == b.json() and a.json()["ok"] is True
    sk = {**h, "Idempotency-Key": "st-1"}
    s1 = tc.post("/shipments/IDEM-3/status", headers=sk, json={"status": "Customs", "note": ""})
    s2 = tc.post("/shipments/IDEM-3/status", headers=sk, json={"status": "Customs", "note": ""})
    assert s1.status_code == s2.status_code == 200 and s1.json() == s2.json()


def test_job_creation_is_idempotent_and_survives_new_sessions(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _login(tc)
    body = {"customer_name": "Idem Co", "origin": "Pune", "destination": "JNPT", "port": "JNPT", "type": "Export"}
    hk = {**h, "Idempotency-Key": "job-key-1"}
    a = tc.post("/jobs", headers=hk, json=body)
    b = tc.post("/jobs", headers=hk, json=body)  # each request uses a fresh DB session: record is durable
    assert a.status_code == 201 and b.status_code == 201 and a.json()["job_ref"] == b.json()["job_ref"]
    db.expire_all()
    from app.models.core import Shipment
    assert db.scalar(select(func.count()).select_from(Shipment).where(Shipment.cust == "Idem Co")) == 1


def test_stale_in_progress_record_is_taken_over(client: tuple[object, Session]) -> None:
    _tc, db = client
    old = datetime.now(UTC) - timedelta(hours=1)
    import hashlib
    db.add(CommandIdempotency(key="stale-1", request_hash=hashlib.sha256(b"x").hexdigest(), status="in_progress", created_at=old, updated_at=old))
    db.commit()
    assert check_and_store_idempotency(db, "stale-1", b"x", lambda: {"ok": True}) == {"ok": True}
    # A fresh in_progress record still blocks.
    db.add(CommandIdempotency(key="fresh-1", request_hash=hashlib.sha256(b"x").hexdigest(), status="in_progress"))
    db.commit()
    try:
        check_and_store_idempotency(db, "fresh-1", b"x", lambda: {"ok": True})
    except Exception as exc:
        assert getattr(exc, "code", "") == "idempotency_in_progress"
    else:
        raise AssertionError("fresh in-progress key must block")
