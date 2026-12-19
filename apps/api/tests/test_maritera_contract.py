"""Every event Portline emits must satisfy the vendored Maritera contract (contracts/schemas/events).

These tests use Maritera's published schemas only. They prove Portline's payloads match the contract on paper;
they do NOT prove a real Maritera deployment accepts them (that needs staging, see PORTLINE_MARITERA_INTEGRATION_CONTRACT.md).
"""

import json
from pathlib import Path

from fastapi.testclient import TestClient
from jsonschema import Draft7Validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import OutboxEvent, Shipment
from tests.test_driver_authorization import _setup

SCHEMAS = Path(__file__).resolve().parents[3] / "contracts" / "schemas" / "events"
SCHEMA_FILE = {
    "job.created": "job_created.json",
    "truck.assigned": "truck_assigned.json",
    "truck.departed_pickup": "truck_departed_pickup.json",
    "container.gated_in_port": "container_gated_in_port.json",
    "road_leg.delayed": "road_leg_delayed.json",
    "truck.arrived_consignee": "truck_arrived_consignee.json",
    "delivery.completed": "delivery_completed.json",
    "pod.uploaded": "pod_uploaded.json",
    "truck.compliance_issue": "truck_compliance_issue.json",
}


def _validate(env: dict) -> list[str]:  # type: ignore[type-arg]
    problems = [e.message for e in Draft7Validator(json.loads((SCHEMAS / "envelope.json").read_text("utf-8-sig"))).iter_errors(env)]
    name = SCHEMA_FILE.get(env["event_type"])
    if name is None:
        return problems + [f"no Maritera schema for {env['event_type']}"]
    problems += [e.message for e in Draft7Validator(json.loads((SCHEMAS / name).read_text("utf-8-sig"))).iter_errors(env["data"])]
    return problems


def test_every_emitted_event_matches_the_vendored_contract(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    h = _setup(tc)
    ops = h["ops"]
    sh = db.scalar(select(Shipment).where(Shipment.ref == "DRV-A"))
    assert sh is not None
    sh.container_no = "MSCU1234567"
    db.commit()
    # A job whose milestones are recorded the way a driver app does: empty payloads, no GPS, no form fields.
    for t in ("truck.arrived_pickup", "pickup.completed", "truck.departed_pickup", "truck.in_transit",
              "truck.arrived_consignee", "road_leg.delayed", "truck.compliance_issue", "container.gated_in_port",
              "delivery.completed"):
        payload: dict[str, object] = {}
        if t == "truck.departed_pickup":
            payload = {"location": {"lat": 19.07, "lng": 72.87}}
        elif t == "truck.arrived_consignee":
            payload = {"consignee_address": "Plot 4, Bhiwandi Logistics Park"}
        elif t == "delivery.completed":
            payload = {"received_by": "R. Mehta"}
        r = tc.post("/jobs/DRV-A/events", headers=ops, json={"type": t, "payload": payload})
        assert r.status_code == 201, (t, r.text)
    job = tc.post("/jobs", headers=ops, json={"customer_name": "Acme", "origin": "A", "destination": "B", "truck_type": "Box truck"}).json()
    tc.post(f"/jobs/{job['job_ref']}/assign-truck", headers=ops, json={"truck_id": "s7"})
    rows = list(db.scalars(select(OutboxEvent).where(OutboxEvent.status == "pending")))
    seen = {r.event_type for r in rows}
    assert {"job.created", "truck.assigned", "truck.departed_pickup", "delivery.completed"} <= seen
    bad = {f"{r.event_type}": _validate(r.payload) for r in rows if _validate(r.payload)}
    assert not bad, bad
