"""D4 cancellation, D6 driver milestones, D7 document security/retention, D8 vehicle categories, Add Truck."""

import threading
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import utcnow
from app.models.core import (
    AssignmentHistory,
    AuditLog,
    Document,
    OutboxEvent,
    PickupRequest,
    Shipment,
    Truck,
)
from app.services import documents as doc_svc
from app.services import malware
from app.services.malware import ScanResult
from tests.test_driver_authorization import _setup

PDF = b"%PDF-1.4 fine"


def _ship(tc: TestClient, ops: dict[str, str], ref: str, **extra: object) -> None:
    body = {"ref": ref, "cust": "Co", "type": "Import", "status": "Documentation", "port": "JNPT", **extra}
    assert tc.post("/shipments", headers=ops, json=body).status_code == 201


# ---------------------------------------------------------------- D4 cancellation
def test_cancel_assigned_job_releases_truck_and_keeps_history(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)
    ops = h["ops"]
    r = tc.post("/shipments/DRV-A/cancel", headers=ops, json={"reason": "Customer withdrew order"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "Cancelled"
    db.expire_all()
    truck = db.scalar(select(Truck).where(Truck.legacy_id == "s1"))
    assert truck is not None and truck.assign is None and truck.status == "Available"
    sh = db.scalar(select(Shipment).where(Shipment.ref == "DRV-A"))
    assert sh is not None
    assert sh.truck_id is None and sh.cancel_reason == "Customer withdrew order" and sh.cancelled_at is not None
    assert sh.cancelled_by
    actions = [a.action for a in db.scalars(select(AssignmentHistory).where(AssignmentHistory.job_ref == sh.job_ref))]
    assert "assigned" in actions and "released" in actions  # earlier history preserved
    assert db.scalar(select(AuditLog).where(AuditLog.action == "job.cancel", AuditLog.entity_id == "DRV-A"))
    # the freed truck can be used for another job
    _ship(tc, ops, "DRV-C")
    assert tc.post("/shipments/DRV-C/assign", headers=ops, json={"truck_id": "s1"}).status_code == 200


def test_cancel_unassigned_requires_reason_role_and_is_idempotent(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)
    ops = h["ops"]
    _ship(tc, ops, "CAN-1")
    assert tc.post("/shipments/CAN-1/cancel", headers=ops, json={"reason": "  "}).status_code == 422
    assert tc.post("/shipments/CAN-1/cancel", headers=ops, json={"reason": "no"}).status_code == 422
    assert tc.post("/shipments/CAN-1/cancel", headers=h["a"], json={"reason": "driver tries it"}).status_code == 403
    assert tc.post("/shipments/CAN-1/cancel", json={"reason": "anonymous"}).status_code == 401
    assert tc.post("/shipments/NOPE/cancel", headers=ops, json={"reason": "does not exist"}).status_code == 404
    first = tc.post("/shipments/CAN-1/cancel", headers=ops, json={"reason": "Duplicate booking"})
    second = tc.post("/shipments/CAN-1/cancel", headers=h["adm"], json={"reason": "Different words later"})
    assert first.status_code == second.status_code == 200
    db.expire_all()
    sh = db.scalar(select(Shipment).where(Shipment.ref == "CAN-1"))
    assert sh is not None and sh.cancel_reason == "Duplicate booking"  # first cancel wins
    n = len(list(db.scalars(select(AuditLog).where(AuditLog.action == "job.cancel", AuditLog.entity_id == "CAN-1"))))
    assert n == 1


def test_cancelled_job_blocks_dispatch_status_events_and_inbound(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)
    ops = h["ops"]
    _ship(tc, ops, "CAN-2")
    db.add(PickupRequest(job_ref=db.scalar(select(Shipment.job_ref).where(Shipment.ref == "CAN-2")), container_no="X", from_node="n", to_address="a", status="pending"))
    db.commit()
    assert tc.post("/shipments/CAN-2/cancel", headers=ops, json={"reason": "Cargo not ready"}).status_code == 200
    assert tc.post("/shipments/CAN-2/assign", headers=ops, json={"truck_id": "s2"}).status_code == 409
    assert tc.post("/jobs/CAN-2/assign-truck", headers=ops, json={"truck_id": "s2"}).status_code == 409
    assert tc.post("/shipments/CAN-2/status", headers=ops, json={"status": "Customs", "note": ""}).status_code == 409
    assert tc.post("/shipments/CAN-2/status", headers=ops, json={"status": "Cancelled", "note": ""}).status_code == 400
    ev = tc.post("/jobs/CAN-2/events", headers=ops, json={"type": "delivery.completed"})
    assert ev.status_code == 409 and ev.json()["code"] == "job_cancelled"
    db.expire_all()
    assert all(p.status == "cancelled" for p in db.scalars(select(PickupRequest)))


def test_cannot_cancel_delivered_job(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _setup(tc)
    assert tc.post("/jobs/DRV-A/events", headers=h["a"], json={"type": "delivery.completed"}).status_code == 201
    r = tc.post("/shipments/DRV-A/cancel", headers=h["ops"], json={"reason": "too late to cancel"})
    assert r.status_code == 409 and r.json()["code"] == "job_delivered"


def test_cancel_event_to_maritera_is_gated_by_flag(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    _ship(tc, h["ops"], "CAN-3")
    _ship(tc, h["ops"], "CAN-4")
    tc.post("/shipments/CAN-3/cancel", headers=h["ops"], json={"reason": "flag is off here"})
    off = db.scalar(select(OutboxEvent).where(OutboxEvent.event_type == "job.cancelled"))
    assert off is not None and off.status == "not_synced" and "no published schema" in (off.last_error or "")
    monkeypatch.setenv("MARITERA_CANCEL_EVENT_ENABLED", "true")
    get_settings.cache_clear()
    tc.post("/shipments/CAN-4/cancel", headers=h["ops"], json={"reason": "flag is on here"})
    db.expire_all()
    on = db.scalars(select(OutboxEvent).where(OutboxEvent.event_type == "job.cancelled").order_by(OutboxEvent.created_at)).all()
    assert [e.status for e in on] == ["not_synced", "pending"]


def test_cancel_and_delivery_race_has_one_consistent_winner(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)
    results: dict[str, int] = {}

    def cancel() -> None:
        results["cancel"] = tc.post("/shipments/DRV-A/cancel", headers=h["ops"], json={"reason": "race cancel"}).status_code

    def deliver() -> None:
        results["deliver"] = tc.post("/jobs/DRV-A/events", headers=h["a"], json={"type": "delivery.completed"}).status_code

    ts = [threading.Thread(target=cancel), threading.Thread(target=deliver)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    db.expire_all()
    sh = db.scalar(select(Shipment).where(Shipment.ref == "DRV-A"))
    assert sh is not None
    if sh.status == "Cancelled":
        assert results["cancel"] == 200 and results["deliver"] in (403, 409)  # 403: truck already released, driver no longer assigned
    else:
        assert sh.status == "Delivered" and results["deliver"] == 201 and results["cancel"] == 409
    truck = db.scalar(select(Truck).where(Truck.legacy_id == "s1"))
    assert truck is not None and truck.assign is None  # released exactly once either way


# ---------------------------------------------------------------- D6 driver milestones
SEQ = ["truck.arrived_pickup", "pickup.completed", "truck.departed_pickup", "truck.in_transit", "truck.arrived_consignee", "delivery.completed"]


def test_driver_records_full_milestone_sequence_with_actor(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)
    for t in SEQ:
        r = tc.post("/jobs/DRV-A/events", headers=h["a"], json={"type": t})
        assert r.status_code == 201, (t, r.text)
        assert r.json()["actor_role"] == "driver" and r.json()["actor_id"]
    sh = tc.get("/shipments/DRV-A", headers=h["ops"]).json()
    assert sh["status"] == "Delivered"
    ev = tc.get("/jobs/DRV-A/events", headers=h["ops"]).json()
    assert [e["type"] for e in ev] == SEQ or {e["type"] for e in ev} == set(SEQ)
    db.expire_all()
    truck = db.scalar(select(Truck).where(Truck.legacy_id == "s1"))
    assert truck is not None and truck.assign is None


def test_driver_cannot_touch_other_jobs_or_admin_actions(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _setup(tc)
    other = tc.post("/jobs/DRV-B/events", headers=h["a"], json={"type": "truck.arrived_pickup"})
    assert other.status_code in (403, 404)
    for t in ("truck.compliance_issue", "road_leg.delayed", "pod.uploaded", "container.gated_in_port", "exception.resolved"):
        r = tc.post("/jobs/DRV-A/events", headers=h["a"], json={"type": t})
        assert r.status_code == 403 and r.json()["code"] == "milestone_not_permitted", t
    assert tc.post("/jobs/DRV-A/assign-truck", headers=h["a"], json={"truck_id": "s7", "force": True}).status_code == 403
    assert tc.post("/jobs/DRV-A/cancel", headers=h["a"], json={"reason": "driver cancel"}).status_code == 403


def test_unassigned_driver_and_ops_roles(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _setup(tc)
    adm, ops = h["adm"], h["ops"]
    _ship(tc, ops, "FREE-1")
    assert tc.post("/jobs/FREE-1/events", headers=h["a"], json={"type": "truck.arrived_pickup"}).status_code in (403, 404)
    assert tc.post("/jobs/FREE-1/events", headers=ops, json={"type": "truck.arrived_pickup"}).status_code == 201
    r = tc.post("/jobs/FREE-1/events", headers=adm, json={"type": "pickup.completed"})
    assert r.status_code == 201 and r.json()["actor_role"] == "admin"


def test_backward_duplicate_and_closed_transitions(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)
    a = h["a"]
    first = tc.post("/jobs/DRV-A/events", headers=a, json={"type": "truck.departed_pickup"})
    assert first.status_code == 201
    again = tc.post("/jobs/DRV-A/events", headers=a, json={"type": "truck.departed_pickup"})  # duplicate submission
    assert again.status_code == 201 and again.json()["id"] == first.json()["id"]
    back = tc.post("/jobs/DRV-A/events", headers=a, json={"type": "truck.arrived_pickup"})
    assert back.status_code == 409 and back.json()["code"] == "invalid_transition"
    assert tc.post("/jobs/DRV-A/events", headers=a, json={"type": "delivery.completed"}).status_code == 201
    # the delivery released the truck, so the driver is no longer assigned; ops still cannot go backwards
    assert tc.post("/jobs/DRV-A/events", headers=a, json={"type": "truck.in_transit"}).status_code in (403, 404)
    late = tc.post("/jobs/DRV-A/events", headers=h["ops"], json={"type": "truck.in_transit"})
    assert late.status_code == 409
    from app.models.core import TrackingEvent
    n = len(list(db.scalars(select(TrackingEvent).where(TrackingEvent.job_ref == first.json()["job_ref"], TrackingEvent.type == "truck.departed_pickup"))))
    assert n == 1


def test_milestone_idempotency_key_replay(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _setup(tc)
    hdr = {**h["a"], "Idempotency-Key": "ms-1"}
    r1 = tc.post("/jobs/DRV-A/events", headers=hdr, json={"type": "truck.arrived_pickup"})
    r2 = tc.post("/jobs/DRV-A/events", headers=hdr, json={"type": "truck.arrived_pickup"})
    assert r1.status_code == r2.status_code == 201 and r1.json()["id"] == r2.json()["id"]


def test_extended_milestones_not_sent_to_maritera_unless_enabled(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)
    sh = db.scalar(select(Shipment).where(Shipment.ref == "DRV-A"))
    assert sh is not None
    sh.container_no = "MSCU1234567"
    db.commit()
    tc.post("/jobs/DRV-A/events", headers=h["a"], json={"type": "truck.arrived_pickup"})
    tc.post("/jobs/DRV-A/events", headers=h["a"], json={"type": "truck.departed_pickup", "payload": {"location": {"lat": 1.0, "lng": 2.0}}})
    rows = {o.event_type: o.status for o in db.scalars(select(OutboxEvent))}
    assert rows["truck.departed_pickup"] == "pending"
    assert rows["truck.arrived_pickup"] == "not_synced"  # recorded and visible, never "delivered"


# ---------------------------------------------------------------- D7 documents
class _Scanner:
    def __init__(self, verdict: str) -> None:
        self.verdict = verdict

    def __call__(self, content: bytes) -> ScanResult:
        return ScanResult(self.verdict, f"fake {self.verdict}")


def _scan(monkeypatch: pytest.MonkeyPatch, verdict: str) -> _Scanner:
    sc = _Scanner(verdict)
    monkeypatch.setattr(doc_svc, "scan_bytes", sc)
    monkeypatch.setenv("MALWARE_SCAN_MODE", "required")
    get_settings.cache_clear()
    return sc


def _up(tc: TestClient, h: dict[str, str], ref: str = "DRV-A", kind: str = "Commercial invoice", data: bytes = PDF) -> object:
    return tc.post(f"/shipments/{ref}/documents", headers=h, data={"kind": kind}, files={"file": ("a.pdf", data, "application/pdf")})


def test_scanner_unavailable_keeps_document_quarantined_then_maintenance_releases(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    tc, db = client
    h = _setup(tc)
    sc = _scan(monkeypatch, "error")
    r = _up(tc, h["ops"])
    assert r.status_code == 201 and r.json()["scanStatus"] == "pending"  # type: ignore[attr-defined]
    doc_id = r.json()["id"]  # type: ignore[attr-defined]
    dl = tc.get(f"/documents/{doc_id}/download", headers=h["ops"])
    assert dl.status_code == 423 and dl.json()["code"] == "document_quarantined"
    assert tc.get(f"/documents/{doc_id}/download", headers=h["adm"]).status_code == 423
    doc = db.get(Document, __import__("uuid").UUID(doc_id))
    assert doc is not None and doc.storage_path.startswith(("quarantine", str(tmp_path))) and "quarantine" in doc.storage_path
    from app.routers.documents import get_storage
    # scanner still down: maintenance must NOT release it
    assert doc_svc.run_document_maintenance(db, get_storage())["scanned"] == 0
    db.expire_all()
    assert db.get(Document, doc.id).scan_status == "pending"  # type: ignore[union-attr]
    sc.verdict = "clean"
    assert doc_svc.run_document_maintenance(db, get_storage())["scanned"] == 1
    ok = tc.get(f"/documents/{doc_id}/download", headers=h["ops"])
    assert ok.status_code == 200 and ok.content == PDF
    hist = [x["action"] for x in tc.get(f"/documents/{doc_id}/history", headers=h["ops"]).json()]
    assert hist[0] == "document.upload" and "document.scanned" in hist and "document.download" in hist


def test_infected_upload_is_rejected_and_object_removed(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    tc, db = client
    h = _setup(tc)
    _scan(monkeypatch, "infected")
    r = _up(tc, h["ops"])
    assert r.status_code == 422 and r.json()["code"] == "malware_detected"  # type: ignore[attr-defined]
    assert not list(db.scalars(select(Document)))
    assert not [p for p in (tmp_path / "docs").rglob("*") if p.is_file()]  # nothing left on disk
    assert db.scalar(select(AuditLog).where(AuditLog.action == "document.infected"))


def test_clean_upload_is_served_and_disabled_mode_is_flagged_unscanned(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _db = client
    h = _setup(tc)
    _scan(monkeypatch, "clean")
    r = _up(tc, h["ops"])
    assert r.json()["scanStatus"] == "clean"  # type: ignore[attr-defined]
    monkeypatch.setattr(doc_svc, "scan_bytes", malware.scan_bytes)
    monkeypatch.setenv("MALWARE_SCAN_MODE", "disabled")
    get_settings.cache_clear()
    r2 = _up(tc, h["ops"], kind="Packing list")
    assert r2.json()["scanStatus"] == "unscanned"  # never reported as clean  # type: ignore[attr-defined]


def test_required_mode_without_scanner_never_marks_clean(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _db = client
    h = _setup(tc)
    monkeypatch.setenv("MALWARE_SCAN_MODE", "required")
    monkeypatch.setenv("CLAMAV_HOST", "")
    get_settings.cache_clear()
    r = _up(tc, h["ops"])
    assert r.json()["scanStatus"] == "pending"  # type: ignore[attr-defined]
    assert tc.get(f"/documents/{r.json()['id']}/download", headers=h["ops"]).status_code == 423  # type: ignore[attr-defined]


def test_retention_soft_delete_restore_and_purge(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    monkeypatch.setenv("RETENTION_COMPLIANCE_DAYS", "30")
    get_settings.cache_clear()
    from app.routers.documents import get_storage
    comp = _up(tc, h["ops"], kind="Commercial invoice").json()  # type: ignore[attr-defined]
    oper = _up(tc, h["ops"], kind="Packing list").json()  # type: ignore[attr-defined]
    assert comp["retentionClass"] == "compliance" and comp["retainUntil"]
    assert oper["retentionClass"] == "operational" and oper["retainUntil"] is None
    blocked = tc.delete(f"/documents/{comp['id']}", headers=h["ops"])
    assert blocked.status_code == 409 and blocked.json()["code"] == "retention_active"
    assert tc.delete(f"/documents/{oper['id']}?reason=wrong+file", headers=h["a"]).status_code == 403
    assert tc.delete(f"/documents/{oper['id']}?reason=wrong+file", headers=h["ops"]).status_code == 200
    assert tc.get(f"/documents/{oper['id']}/download", headers=h["ops"]).status_code == 404
    assert oper["id"] not in [d["id"] for d in tc.get("/shipments/DRV-A/documents", headers=h["ops"]).json()]
    assert tc.post(f"/documents/{oper['id']}/restore", headers=h["ops"]).status_code == 403  # admin only
    assert tc.post(f"/documents/{oper['id']}/restore", headers=h["adm"]).status_code == 200
    assert tc.get(f"/documents/{oper['id']}/download", headers=h["ops"]).status_code == 200
    # delete again, age past the recovery window -> purge removes record and object, keeps audit
    assert tc.delete(f"/documents/{oper['id']}", headers=h["ops"]).status_code == 200
    d = db.get(Document, __import__("uuid").UUID(oper["id"]))
    assert d is not None
    d.deleted_at = utcnow() - timedelta(days=get_settings().document_recovery_days + 1)
    db.commit()
    assert tc.post(f"/documents/{oper['id']}/restore", headers=h["adm"]).status_code == 410
    assert doc_svc.run_document_maintenance(db, get_storage())["purged"] == 1
    db.expire_all()
    assert db.get(Document, d.id) is None
    acts = {a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity_id == oper["id"]))}
    assert {"document.upload", "document.delete", "document.restore", "document.purged"} <= acts


def test_expired_retention_is_soft_deleted_by_maintenance(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _setup(tc)
    monkeypatch.setenv("RETENTION_POD_DAYS", "1")
    get_settings.cache_clear()
    from app.routers.documents import get_storage
    pod = _up(tc, h["a"], kind="Proof of delivery")
    assert pod.json()["retentionClass"] == "pod"  # type: ignore[attr-defined]
    d = db.get(Document, __import__("uuid").UUID(pod.json()["id"]))  # type: ignore[attr-defined]
    assert d is not None
    d.retain_until = utcnow() - timedelta(hours=1)
    db.commit()
    assert doc_svc.run_document_maintenance(db, get_storage())["expired"] == 1
    db.expire_all()
    assert db.get(Document, d.id).deleted_at is not None  # type: ignore[union-attr]


# ---------------------------------------------------------------- D8 vehicle categories / Add Truck
def test_unknown_vehicle_category_rejected_valid_allowed_without_truck(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _setup(tc)
    ops = h["ops"]
    job = {"customer_name": "Acme", "origin": "A", "destination": "B"}
    bad = tc.post("/jobs", headers=ops, json={**job, "truck_type": "Hovercraft"})
    assert bad.status_code == 422 and "Supported categories" in bad.text
    assert tc.post("/shipments", headers=ops, json={"ref": "D8-X", "cust": "C", "truckType": "Spaceship"}).status_code == 422
    ok = tc.post("/jobs", headers=ops, json={**job, "truck_type": "Tanker"})  # no tanker with a free slot is fine
    assert ok.status_code == 201 and ok.json()["truck_id"] == "" and ok.json()["truck_type"] == "Tanker"
    alias = tc.post("/jobs", headers=ops, json={**job, "truck_type": "reefer"})
    assert alias.status_code == 201 and alias.json()["truck_type"] == "Refrigerated"
    assert tc.patch(f"/shipments/{ok.json()['ref']}", headers=ops, json={"truckType": "Hovercraft"}).status_code == 422


def test_duplicate_registration_and_photo_upload(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _setup(tc)
    ops = h["ops"]
    body = {"name": "Dup1", "cat": "Box truck", "cap": "8 t", "make": "Eicher", "region": "Mumbai / JNPT", "vehicleRegistration": "MH12AB1234"}
    assert tc.post("/trucks", headers=ops, json=body).status_code == 201
    dup = tc.post("/trucks", headers=ops, json={**body, "name": "Dup2", "vehicleRegistration": "mh12ab1234"})
    assert dup.status_code == 409 and dup.json()["code"] == "duplicate_registration"
    other = tc.post("/trucks", headers=ops, json={**body, "name": "Dup3", "vehicleRegistration": "MH12AB9999"}).json()
    assert tc.patch(f"/trucks/{other['id']}", headers=ops, json={"vehicleRegistration": "MH12AB1234"}).status_code == 409
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
    assert tc.post(f"/trucks/{other['id']}/photo", headers=h["a"], files={"file": ("p.png", png, "image/png")}).status_code == 403
    assert tc.post(f"/trucks/{other['id']}/photo", headers=ops, files={"file": ("p.exe", png, "image/png")}).status_code == 422
    assert tc.post(f"/trucks/{other['id']}/photo", headers=ops, files={"file": ("p.png", b"MZ" + b"0" * 64, "image/png")}).status_code == 422
    up = tc.post(f"/trucks/{other['id']}/photo", headers=ops, files={"file": ("p.png", png, "image/png")})
    assert up.status_code == 200 and up.json()["photoUrl"] == f"/trucks/{other['id']}/photo"
    got = tc.get(f"/trucks/{other['id']}/photo", headers=ops)
    assert got.status_code == 200 and got.content == png and got.headers["content-type"] == "image/png"
    assert tc.get(f"/trucks/{other['id']}/photo", headers=h["b"]).status_code == 403  # another driver
    assert tc.get(f"/trucks/{other['id']}/photo").status_code == 401


def test_concurrent_duplicate_registration_creates_one_truck(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)
    codes: list[int] = []
    body = {"name": "Race", "cat": "Van", "cap": "2 t", "make": "Tata", "region": "Mumbai / JNPT", "vehicleRegistration": "MH14CD4321"}

    def go(i: int) -> None:
        codes.append(tc.post("/trucks", headers={**h["ops"], "Idempotency-Key": f"k{i}"}, json={**body, "name": f"Race{i}"}).status_code)

    ts = [threading.Thread(target=go, args=(i,)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(codes) == [201, 409, 409, 409]
    assert len(list(db.scalars(select(Truck).where(Truck.vehicle_registration == "MH14CD4321")))) == 1


# ------------------------------------------- scanner socket behaviour (protocol emulator, NOT real ClamAV)
def _clamd_emulator(reply: bytes | None, hang: bool = False):  # type: ignore[no-untyped-def]
    import socket

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def serve() -> None:
        conn, _ = srv.accept()
        with conn:
            data = b""
            while not data.endswith(b"\x00\x00\x00\x00"):  # INSTREAM terminator (zero-length chunk)
                part = conn.recv(65536)
                if not part:
                    break
                data += part
            assert data.startswith(b"zINSTREAM\0")
            if hang:
                import time

                time.sleep(2)
            elif reply is not None:
                conn.sendall(reply)

    threading.Thread(target=serve, daemon=True).start()
    return srv, srv.getsockname()[1]


@pytest.mark.parametrize(("reply", "hang", "verdict"), [
    (b"stream: OK\0", False, "clean"),
    (b"stream: Eicar-Signature FOUND\0", False, "infected"),
    (None, True, "error"),  # scanner accepts the connection but never answers: timeout, not clean
])
def test_scanner_over_real_socket(monkeypatch: pytest.MonkeyPatch, reply: bytes | None, hang: bool, verdict: str) -> None:
    srv, port = _clamd_emulator(reply, hang)
    monkeypatch.setenv("MALWARE_SCAN_MODE", "required")
    monkeypatch.setenv("CLAMAV_HOST", "127.0.0.1")
    monkeypatch.setenv("CLAMAV_PORT", str(port))
    monkeypatch.setenv("CLAMAV_TIMEOUT_SECONDS", "0.5")
    get_settings.cache_clear()
    try:
        assert malware.scan_bytes(b"payload" * 20000).verdict == verdict
    finally:
        srv.close()
        get_settings.cache_clear()


def test_scanner_connection_refused_is_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nothing listens here now
    monkeypatch.setenv("MALWARE_SCAN_MODE", "required")
    monkeypatch.setenv("CLAMAV_HOST", "127.0.0.1")
    monkeypatch.setenv("CLAMAV_PORT", str(port))
    get_settings.cache_clear()
    assert malware.scan_bytes(b"x").verdict == "error"
    get_settings.cache_clear()
