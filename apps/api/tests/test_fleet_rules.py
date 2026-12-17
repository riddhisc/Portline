import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.core import AssignmentHistory, Shipment, Truck
from app.services.fleet_rules import parse_capacity_tonnes, parse_weight_kg


def _login(tc: TestClient, email: str = "ops@portline.demo", pw: str = "OpsDemo!2026") -> dict[str, str]:
    res = tc.post("/auth/login", json={"email": email, "password": pw})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _ship(tc: TestClient, h: dict[str, str], ref: str, **extra: str) -> None:
    body = {"ref": ref, "cust": "Test Co", "type": "Import", "status": "Documentation", "port": "JNPT", **extra}
    assert tc.post("/shipments", headers=h, json=body).status_code == 201


def test_capacity_and_weight_parsing_units() -> None:
    assert parse_capacity_tonnes("28 t") == 28
    assert parse_capacity_tonnes("1.5 t") == 1.5
    assert parse_capacity_tonnes("12 tonnes") == 12
    assert parse_capacity_tonnes("500 kg") == 0.5
    assert parse_capacity_tonnes("big") is None
    assert parse_weight_kg("2,500") == 2500
    assert parse_weight_kg("2 t") == 2000
    assert parse_weight_kg("heavy") is None


def test_assignment_history_records_assign_reassign_release(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _login(tc)
    _ship(tc, h, "FLT-1")
    _ship(tc, h, "FLT-2")
    assert tc.post("/shipments/FLT-1/assign", headers=h, json={"truck_id": "s1"}).status_code == 200
    assert tc.post("/shipments/FLT-2/assign", headers=h, json={"truck_id": "s1", "force": True}).status_code == 200
    assert tc.post("/trucks/s1/release", headers=h).status_code == 200
    db.expire_all()
    rows = list(db.scalars(select(AssignmentHistory).order_by(AssignmentHistory.created_at)))
    actions = [(r.ref, r.action) for r in rows]
    assert ("FLT-1", "assigned") in actions
    assert ("FLT-2", "reassigned") in actions
    assert ("FLT-2", "released") in actions
    assert all(r.actor_id for r in rows)
    truck = db.scalar(select(Truck).where(Truck.legacy_id == "s1"))
    assert truck is not None and truck.status == "Available" and truck.assign is None
    sh1 = db.scalar(select(Shipment).where(Shipment.ref == "FLT-1"))
    assert sh1 is not None and sh1.truck_id is None


def test_maintenance_and_busy_trucks_are_blocked(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _login(tc)
    _ship(tc, h, "FLT-3")
    res = tc.post("/shipments/FLT-3/assign", headers=h, json={"truck_id": "s4"})  # seeded in Maintenance
    assert res.status_code == 400 and res.json()["code"] == "truck_maintenance"
    res = tc.post("/shipments/FLT-3/assign", headers=h, json={"truck_id": "s0"})  # seeded In use
    assert res.status_code == 400


def test_delivery_releases_the_truck(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _login(tc)
    _ship(tc, h, "FLT-4", status="Out for delivery")
    assert tc.post("/shipments/FLT-4/assign", headers=h, json={"truck_id": "s7"}).status_code == 200
    res = tc.post("/shipments/FLT-4/status", headers=h, json={"status": "Delivered", "note": ""})
    assert res.status_code == 200, res.text
    db.expire_all()
    truck = db.scalar(select(Truck).where(Truck.legacy_id == "s7"))
    assert truck is not None and truck.status == "Available" and truck.assign is None


def test_owner_decided_rules_are_on_by_default() -> None:
    from app.core.config import Settings

    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert (s.fleet_enforce_truck_type, s.fleet_enforce_region, s.fleet_enforce_capacity) == (True, True, True)


def test_region_mismatch_can_be_overridden_with_force(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _db = client
    h = _login(tc)
    _ship(tc, h, "FLT-6", truckType="Refrigerated")
    monkeypatch.setenv("FLEET_ENFORCE_REGION", "true")
    get_settings.cache_clear()
    blocked = tc.post("/shipments/FLT-6/assign", headers=h, json={"truck_id": "s3"})  # Chennai truck, JNPT shipment
    assert blocked.status_code == 422 and blocked.json()["code"] == "region_mismatch"
    forced = tc.post("/shipments/FLT-6/assign", headers=h, json={"truck_id": "s3", "force": True})
    assert forced.status_code == 200, forced.text


def test_type_and_capacity_are_strict_even_with_force(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _db = client
    h = _login(tc)
    _ship(tc, h, "FLT-7", truckType="Flatbed", weight="9000")
    monkeypatch.setenv("FLEET_ENFORCE_TRUCK_TYPE", "true")
    get_settings.cache_clear()
    r = tc.post("/shipments/FLT-7/assign", headers=h, json={"truck_id": "s1", "force": True})  # Box truck
    assert r.status_code == 422 and r.json()["code"] == "truck_type_mismatch"
    monkeypatch.setenv("FLEET_ENFORCE_CAPACITY", "true")
    get_settings.cache_clear()
    _ship(tc, h, "FLT-8", truckType="Box truck", weight="9000")
    r = tc.post("/shipments/FLT-8/assign", headers=h, json={"truck_id": "s1", "force": True})  # 6 t box truck
    assert r.status_code == 422 and r.json()["code"] == "capacity_exceeded"


def test_optional_compatibility_rules(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _db = client
    h = _login(tc)
    _ship(tc, h, "FLT-5", weight="9000")
    monkeypatch.setenv("FLEET_ENFORCE_CAPACITY", "true")
    get_settings.cache_clear()
    res = tc.post("/shipments/FLT-5/assign", headers=h, json={"truck_id": "s1"})  # 6 t
    assert res.status_code == 422 and res.json()["code"] == "capacity_exceeded"
    res = tc.post("/shipments/FLT-5/assign", headers=h, json={"truck_id": "s2"})  # 22 t flatbed (In use)
    assert res.json()["code"] != "capacity_exceeded"
    monkeypatch.setenv("FLEET_ENFORCE_REGION", "true")
    get_settings.cache_clear()
    res = tc.post("/shipments/FLT-5/assign", headers=h, json={"truck_id": "s3"})  # Chennai truck, JNPT shipment
    assert res.status_code == 422 and res.json()["code"] == "region_mismatch"
    monkeypatch.setenv("FLEET_ENFORCE_TRUCK_TYPE", "true")
    get_settings.cache_clear()
    res = tc.post("/shipments/FLT-5/assign", headers=h, json={"truck_id": "s6"})  # Refrigerated vs requested type
    assert res.json()["code"] in {"truck_type_mismatch", "region_mismatch"}


def test_concurrent_assignment_of_one_truck_has_single_winner(client: tuple[TestClient, Session]) -> None:
    """Two requests race for the same free truck: exactly one may win. (On PostgreSQL this exercises
    the SELECT ... FOR UPDATE ordering; SQLite serialises writers, so it is a weaker check there.)"""
    tc, db = client
    h = _login(tc)
    for ref in ("RACE-1", "RACE-2", "RACE-3", "RACE-4"):
        _ship(tc, h, ref)
    results: list[int] = []
    lock = threading.Lock()

    def go(ref: str) -> None:
        with TestClient(tc.app) as c2:
            r = c2.post(f"/shipments/{ref}/assign", headers=h, json={"truck_id": "s6"})
        with lock:
            results.append(r.status_code)

    threads = [threading.Thread(target=go, args=(r,)) for r in ("RACE-1", "RACE-2", "RACE-3", "RACE-4")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(200) == 1, results
    assert all(code in (200, 400, 409) for code in results)
    db.expire_all()
    holders = list(db.scalars(select(Shipment).where(Shipment.ref.like("RACE-%"), Shipment.truck_id.is_not(None))))
    assert len(holders) == 1
    truck = db.scalar(select(Truck).where(Truck.legacy_id == "s6"))
    assert truck is not None and truck.assign is not None and truck.assign["ref"] == holders[0].ref


