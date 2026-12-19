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


def _enable(monkeypatch: pytest.MonkeyPatch, *rules: str) -> None:
    for r in rules:
        monkeypatch.setenv(f"FLEET_ENFORCE_{r}", "true")
    get_settings.cache_clear()


def test_vehicle_type_is_strict_and_cannot_be_overridden(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _db = client
    h = _login(tc)
    _enable(monkeypatch, "TRUCK_TYPE")
    _ship(tc, h, "TYP-1", truckType="Flatbed")
    r = tc.post("/shipments/TYP-1/assign", headers=h, json={"truck_id": "s1", "force": True, "region_override": True, "region_override_reason": "x" * 20})
    assert r.status_code == 422 and r.json()["code"] == "truck_type_mismatch"  # s1 is a Box truck
    _ship(tc, h, "TYP-2", truckType="Box truck")
    assert tc.post("/shipments/TYP-2/assign", headers=h, json={"truck_id": "s1"}).status_code == 200


def test_type_aliases_only_normalise_spelling() -> None:
    from app.services.fleet_rules import canonical_truck_type, types_compatible

    assert canonical_truck_type("reefer") == "Refrigerated" and canonical_truck_type("FLAT BED") == "Flatbed"
    assert types_compatible("reefer", "Refrigerated")
    assert not types_compatible("Van", "Box truck")  # no substitution without a business decision
    assert not types_compatible("Tanker", "Refrigerated")


def test_region_mismatch_blocked_by_default_and_force_does_not_bypass(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _db = client
    h = _login(tc)
    _enable(monkeypatch, "REGION")
    _ship(tc, h, "REG-1")  # JNPT -> Mumbai / JNPT
    r = tc.post("/shipments/REG-1/assign", headers=h, json={"truck_id": "s3"})  # Chennai truck
    assert r.status_code == 422 and r.json()["code"] == "region_mismatch"
    r = tc.post("/shipments/REG-1/assign", headers=h, json={"truck_id": "s3", "force": True})
    assert r.status_code == 422 and r.json()["code"] == "region_mismatch"  # truck-reassign flag is separate


def test_region_override_needs_reason_and_records_history(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, db = client
    h = _login(tc)
    _enable(monkeypatch, "REGION")
    _ship(tc, h, "REG-2")
    no_reason = tc.post("/shipments/REG-2/assign", headers=h, json={"truck_id": "s3", "region_override": True})
    assert no_reason.status_code == 422 and no_reason.json()["code"] == "override_reason_required"
    short = tc.post("/shipments/REG-2/assign", headers=h, json={"truck_id": "s3", "region_override": True, "region_override_reason": "urgent"})
    assert short.status_code == 422 and short.json()["code"] == "override_reason_required"
    ok = tc.post("/shipments/REG-2/assign", headers=h, json={"truck_id": "s3", "region_override": True, "region_override_reason": "Customer escalation, no local reefer free"})
    assert ok.status_code == 200, ok.text
    db.expire_all()
    row = db.scalar(select(AssignmentHistory).where(AssignmentHistory.ref == "REG-2"))
    assert row is not None and row.region_override is True
    assert (row.truck_region, row.shipment_region) == ("Chennai", "Mumbai / JNPT")
    assert row.reason == "Customer escalation, no local reefer free" and row.actor_id
    from app.models.core import AuditLog

    audits = [a for a in db.scalars(select(AuditLog)) if a.action == "truck.assign" and "region_override" in str(a.after)]
    assert audits and "Customer escalation" in str(audits[0].after)


def test_region_override_is_limited_to_admin_and_ops(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _db = client
    ops = _login(tc)
    admin = _login(tc, "admin@portline.demo", "AdminDemo!2026")
    viewer = _login(tc, "viewer@portline.demo", "ViewerDemo!2026")
    _enable(monkeypatch, "REGION")
    body = {"truck_id": "s3", "region_override": True, "region_override_reason": "Customer escalation, no local reefer free"}
    _ship(tc, ops, "REG-3")
    assert tc.post("/shipments/REG-3/assign", headers=viewer, json=body).status_code == 403
    assert tc.post("/shipments/REG-3/assign", headers=admin, json=body).status_code == 200
    # Partner API clients (no signed-in user) can never override.
    from app.core.errors import AppError
    from app.models.core import Shipment, Truck
    from app.services.fleet_rules import check_assignment_compatibility

    sh = Shipment(ref="X", type="Import", cust="c", region="Mumbai / JNPT", truck_type="Refrigerated")
    tr = Truck(name="T", cat="Refrigerated", region="Chennai", cap="9 t")
    with pytest.raises(AppError) as e:
        check_assignment_compatibility(sh, tr, None, True, "Customer escalation, no local reefer free")
    assert e.value.code == "override_not_permitted" and e.value.status_code == 403


def test_capacity_is_strict_with_no_margin(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _db = client
    h = _login(tc)
    _enable(monkeypatch, "CAPACITY")
    _ship(tc, h, "CAP-1", weight="6001")  # s1 = 6 t
    r = tc.post("/shipments/CAP-1/assign", headers=h, json={"truck_id": "s1", "force": True})
    assert r.status_code == 422 and r.json()["code"] == "capacity_exceeded"
    _ship(tc, h, "CAP-2", weight="6600")  # +10 % would have passed; must not
    assert tc.post("/shipments/CAP-2/assign", headers=h, json={"truck_id": "s1"}).status_code == 422
    _ship(tc, h, "CAP-3", weight="6000")  # exactly at rating is allowed
    assert tc.post("/shipments/CAP-3/assign", headers=h, json={"truck_id": "s1"}).status_code == 200
    _ship(tc, h, "CAP-4", weight="lots")
    r = tc.post("/shipments/CAP-4/assign", headers=h, json={"truck_id": "s6"})
    assert r.status_code == 422 and r.json()["code"] == "capacity_unverifiable"


def test_rules_are_enabled_in_deployment_config() -> None:
    from pathlib import Path

    from pydantic import ValidationError

    from app.core.config import Settings

    text = (Path(__file__).resolve().parents[3] / "render.yaml").read_text()
    for rule in ("TRUCK_TYPE", "REGION", "CAPACITY"):
        assert f'key: FLEET_ENFORCE_{rule}\n        value: "true"' in text
    prod = dict(app_env="production", jwt_secret="x" * 40, storage_backend="s3", rate_limit_enabled=True,
                cors_origins="https://p.example.com", database_url="postgresql+psycopg://u:p@db/p",
                clamav_host="clam.internal", malware_scan_mode="required")
    Settings(_env_file=None, **prod)  # type: ignore[arg-type]
    for off in ("fleet_enforce_truck_type", "fleet_enforce_region", "fleet_enforce_capacity"):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **{**prod, off: False})  # type: ignore[arg-type]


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


