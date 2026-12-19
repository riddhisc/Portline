"""Job cancellation (D4).

Authorised ops/admin users cancel a job with a mandatory reason. Cancelling releases the assigned truck
and driver (assignment history is kept), cancels open pickup requests and closes the job to delivery
milestones and dispatch. Repeating the cancel is a no-op. The shipment row is locked so a cancel and a
delivery milestone arriving together have exactly one winner.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.db.base import utcnow
from app.models.core import PickupRequest, Shipment, Truck, User
from app.schemas.integration import JobOut
from app.services.audit import log_audit
from app.services.fleet import _release_truck_internal, shipment_write_lock, truck_public_id
from app.services.jobs import serialize_job
from app.services.outbox import enqueue_outbox_event
from app.services.rules import now_iso

CANCEL_ROLES = {"admin", "ops"}
MIN_CANCEL_REASON = 5


def cancel_job(db: Session, job_ref: str, reason: str, actor: Any) -> JobOut:
    if not isinstance(actor, User) or actor.role not in CANCEL_ROLES:
        raise AppError("forbidden", "Only operations or admin users can cancel a job.", 403)
    why = " ".join((reason or "").split())
    if len(why) < MIN_CANCEL_REASON:
        raise AppError(
            "cancel_reason_required",
            f"A cancellation reason of at least {MIN_CANCEL_REASON} characters is required.",
            422,
        )
    with shipment_write_lock(db):
        return _cancel(db, job_ref, why, actor)


def _cancel(db: Session, job_ref: str, why: str, actor: User) -> JobOut:
    found = db.scalar(select(Shipment).where((Shipment.job_ref == job_ref) | (Shipment.ref == job_ref)))
    if not found:
        raise AppError("not_found", f"Job {job_ref} not found.", 404)
    # Lock order is shipment, then truck (same as assignment) so the two can never deadlock.
    sh = db.scalar(
        select(Shipment)
        .where(Shipment.id == found.id)
        .options(selectinload(Shipment.legs))
        .with_for_update()
        .execution_options(populate_existing=True)
    ) or found
    if sh.status == "Cancelled":
        return serialize_job(sh)  # idempotent: nothing changes, nothing is emitted twice
    if sh.status == "Delivered":
        raise AppError("job_delivered", f"{sh.ref} is already delivered and cannot be cancelled.", 409)

    released = ""
    if sh.truck_id:
        truck = db.scalar(
            select(Truck)
            .where(Truck.id == sh.truck_id)
            .options(selectinload(Truck.driver), selectinload(Truck.maint_records))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if truck is not None:
            released = f"{truck_public_id(truck)}"
            _release_truck_internal(db, truck, sh, f"job cancelled: {why}", actor, commit=False)
        else:
            sh.truck_id = None
    for leg in sh.legs or []:
        leg.truck_id = None
        leg.driver_id = None

    before = {"status": sh.status, "truck": released}
    sh.status = "Cancelled"
    sh.cancelled_at = utcnow()
    sh.cancelled_by = str(actor.id)
    sh.cancel_reason = why[:255]
    sh.history = [{"t": now_iso(), "e": f"Job cancelled by {actor.email}: {why}"}] + list(sh.history or [])
    for req in db.scalars(
        select(PickupRequest).where(PickupRequest.job_ref == sh.job_ref, PickupRequest.status == "pending")
    ):
        req.status = "cancelled"
    log_audit(
        db, actor, "job.cancel", "shipment", sh.ref, before,
        {"status": "Cancelled", "reason": why, "released_truck": released},
    )
    # Recorded either way: sent when MARITERA_CANCEL_EVENT_ENABLED, otherwise kept as "not_synced" and visible.
    enqueue_outbox_event(
        db, "job.cancelled", sh.job_ref,
        {"job_ref": sh.job_ref, "reason": why, "cancelled_at": now_iso(), "cancelled_by": actor.email},
    )
    db.commit()
    db.refresh(sh)
    return serialize_job(sh)
