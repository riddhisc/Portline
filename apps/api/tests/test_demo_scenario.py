"""Test demo scenario loading through service layer:

- Creates jobs through service layer (jobs, legs, events)
- Verifies outbox rows and audit entries are generated
- Confirms idempotency: running twice does not duplicate jobs or records
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.core import AuditLog, OutboxEvent, Shipment, TrackingEvent
from app.seed import seed_sahyadri_jobs
from app.services import outbox as outbox_svc


def test_demo_scenario_creation_and_idempotency(
    client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, db_session = client
    # No real network from tests: the seed dispatches the outbox at the end.
    monkeypatch.setattr(outbox_svc, "_post", lambda url, body, headers: None)
    # 1. Run demo scenario first time
    seed_sahyadri_jobs(db_session)

    # Verify shipments created
    sahyadri_jobs = list(
        db_session.scalars(select(Shipment).where(Shipment.cust == "Sahyadri Exports Pvt Ltd"))
    )
    assert len(sahyadri_jobs) == 3, f"Expected 3 demo jobs, found {len(sahyadri_jobs)}"

    job_refs = [j.job_ref for j in sahyadri_jobs]
    for j in sahyadri_jobs:
        assert j.job_ref.startswith("JOB-2026-")
        assert j.legs is not None
        assert len(j.legs) >= 1

    # Verify tracking events exist
    events_count = db_session.scalar(
        select(func.count(TrackingEvent.id)).where(TrackingEvent.shipment_id.in_([j.id for j in sahyadri_jobs]))
    )
    assert events_count and events_count >= 1, "Expected tracking events to be created for assigned jobs"

    # Verify outbox rows exist for these jobs
    outbox_count = db_session.scalar(
        select(func.count(OutboxEvent.id)).where(OutboxEvent.job_ref.in_(job_refs))
    )
    assert outbox_count and outbox_count >= 3, "Expected at least 3 outbox events for created jobs"

    # Verify audit entries exist for these jobs
    audit_count = db_session.scalar(
        select(func.count(AuditLog.id)).where(AuditLog.entity_id.in_(job_refs))
    )
    assert audit_count and audit_count >= 3, "Expected audit log entries for created jobs"

    # Record baseline counts before running second time
    shipment_count_before = db_session.scalar(select(func.count(Shipment.id)))

    # 2. Run demo scenario a second time
    seed_sahyadri_jobs(db_session)

    # 3. Assert idempotency - no duplication
    shipment_count_after = db_session.scalar(select(func.count(Shipment.id)))
    assert shipment_count_after == shipment_count_before, "Running demo scenario twice must not duplicate shipments"

    sahyadri_jobs_second_run = list(
        db_session.scalars(select(Shipment).where(Shipment.cust == "Sahyadri Exports Pvt Ltd"))
    )
    assert len(sahyadri_jobs_second_run) == 3, "Expected still exactly 3 Sahyadri jobs"
