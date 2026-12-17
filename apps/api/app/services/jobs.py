import base64
import hashlib
import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TypeVar

from pydantic import BaseModel
from sqlalchemy import and_, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import AppError
from app.models.core import (
    CommandIdempotency,
    Customer,
    InboundEvent,
    PickupRequest,
    Shipment,
    ShipmentLeg,
    TrackingEvent,
    Truck,
    User,
)
from app.repositories.core import TruckRepository
from app.schemas.integration import (
    AvailableTruckOut,
    JobCreate,
    JobLegOut,
    JobOut,
    PickupRequestCreate,
    PickupRequestOut,
    TrackingEventCreate,
    TrackingEventOut,
)
from app.services.audit import log_audit
from app.services.fleet import assign_truck, release_shipment_truck, truck_public_id
from app.services.outbox import enqueue_outbox_event
from app.services.rules import PORTS, compute_delay, now_iso

T = TypeVar("T")
def require_assigned_driver(sh: Shipment, actor: User | None) -> None:
    if actor and actor.role == "driver" and (
        not sh.truck or not sh.truck.driver or sh.truck.driver.user_id != actor.id
    ):
        raise AppError("forbidden", "This job is not assigned to the authenticated driver.", 403)


def check_and_store_idempotency(
    db: Session,
    key: str | None,
    raw_body: bytes,
    result_generator: Callable[[], T],
) -> T:
    """Run ``result_generator`` at most once per ``key``, durably (PostgreSQL-backed).

    The idempotency row and the command's own writes commit in ONE transaction: while the generator
    runs, ``db.commit`` is redirected to ``db.flush``. A crash therefore leaves neither, so a retry
    simply runs the command again; a committed command always has its completed record. Concurrent
    duplicates block on the unique key (PostgreSQL) until the first transaction ends, then replay
    its stored response. A legacy ``in_progress`` row older than IDEMPOTENCY_STALE_SECONDS is taken
    over instead of blocking the key forever.
    """
    if not key:
        return result_generator()

    body_hash = hashlib.sha256(raw_body).hexdigest()
    record = db.scalar(select(CommandIdempotency).where(CommandIdempotency.key == key).with_for_update())
    if record:
        if record.request_hash != body_hash:
            raise AppError("idempotency_conflict", "Idempotency key reused with mismatched body.", 409)
        if record.status == "completed" and record.response is not None:
            return record.response  # type: ignore[return-value]
        updated = record.updated_at if record.updated_at.tzinfo else record.updated_at.replace(tzinfo=UTC)
        age = (datetime.now(UTC) - updated).total_seconds()
        if age < get_settings().idempotency_stale_seconds:
            raise AppError("idempotency_in_progress", "A request with this key is already in progress.", 409)
        record.updated_at = datetime.now(UTC)  # stale: take over
    else:
        record = CommandIdempotency(key=key, request_hash=body_hash, status="in_progress")
        db.add(record)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(select(CommandIdempotency).where(CommandIdempotency.key == key))
            if existing and existing.request_hash != body_hash:
                raise AppError("idempotency_conflict", "Idempotency key reused with mismatched body.", 409) from None
            if existing and existing.status == "completed" and existing.response is not None:
                return existing.response  # type: ignore[return-value]
            raise AppError("idempotency_in_progress", "A request with this key is already in progress.", 409) from None

    real_commit = db.commit
    db.commit = db.flush  # type: ignore[method-assign]
    try:
        result = result_generator()
    except BaseException:
        db.commit = real_commit  # type: ignore[method-assign]
        db.rollback()
        raise
    db.commit = real_commit  # type: ignore[method-assign]
    if isinstance(result, BaseModel):
        record.response = result.model_dump(mode="json")
    else:
        record.response = result if isinstance(result, dict) else {"value": result}
    record.status = "completed"
    db.commit()
    return result


def get_next_job_ref(db: Session) -> str:
    """JOB-YYYY-NNNNNN. PostgreSQL uses the job_ref_seq sequence (created by migration 0002).

    A missing sequence on PostgreSQL is a deployment error and is raised, not swallowed (catching
    it would also leave the transaction aborted). SQLite (unit tests only) derives the next number
    from the highest existing job_ref so it can never collide after deletions.
    """
    year = datetime.now(UTC).year
    bind = db.get_bind()
    if bind.dialect.name == "postgresql":
        val = db.execute(text("SELECT nextval('job_ref_seq')")).scalar()
        val_int = int(val) if val is not None else 1
    else:
        db.flush()  # sessions use autoflush=False: make pending shipments visible to the query
        refs = db.scalars(select(Shipment.job_ref).where(Shipment.job_ref.is_not(None))).all()
        numbers = [int(r.rsplit("-", 1)[-1]) for r in refs if r and r.rsplit("-", 1)[-1].isdigit()]
        val_int = (max(numbers) if numbers else 0) + 1
    return f"JOB-{year}-{val_int:06d}"


def serialize_job(sh: Shipment) -> JobOut:
    t_id = truck_public_id(sh.truck) if sh.truck else ""
    return JobOut(
        job_ref=sh.job_ref,
        ref=sh.ref,
        type=sh.type,
        status=sh.status,
        customer_name=sh.cust,
        origin=sh.origin,
        destination=sh.dest,
        port=sh.port,
        region=sh.region,
        cargo=sh.cargo,
        hs=sh.hs,
        container_no=sh.container_no or None,
        truck_type=sh.truck_type,
        truck_id=t_id,
        truck_name=sh.truck_name,
        vehicle_registration=(sh.truck.vehicle_registration if sh.truck else "") or "",
        gstin=sh.gstin or "",
        eway_bill_no=sh.eway_bill_no or "",
        eway_generated_at=sh.eway_generated_at or "",
        eta=sh.eta,
        actual=sh.actual,
        delay=sh.delay,
        held_from=sh.held_from,
        created_at=sh.created_at,
        updated_at=sh.updated_at,
    )


def encode_job_cursor(row: Shipment) -> str:
    raw = json.dumps({"u": row.updated_at.isoformat(), "r": row.job_ref}, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_job_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        return datetime.fromisoformat(data["u"]), str(data["r"])
    except Exception as exc:
        raise AppError("invalid_cursor", "The pagination cursor is invalid.", 422) from exc


def list_jobs(
    db: Session,
    status: str | None = None,
    kind: str | None = None,
    customer: str | None = None,
    updated_since: datetime | None = None,
    limit: int = 50,
    sort: str | None = None,
    cursor: str | None = None,
    next_cursor_out: list[str] | None = None,
) -> list[JobOut]:
    """List jobs. Default order is newest-created first (UI behaviour, unchanged).

    With ``sort="updated_asc"`` rows are returned by ``(updated_at, job_ref)`` ascending and are
    keyset-paginated: a ``cursor`` resumes after the last row of the previous page, and when more
    rows remain the next cursor is appended to ``next_cursor_out``. This is the stable order a
    partner needs to reconcile every change without skipping or repeating jobs.
    """
    keyset = sort == "updated_asc"
    stmt = select(Shipment).options(selectinload(Shipment.truck), selectinload(Shipment.legs))
    if keyset:
        stmt = stmt.order_by(Shipment.updated_at.asc(), Shipment.job_ref.asc())
        if cursor:
            last_updated, last_ref = decode_job_cursor(cursor)
            stmt = stmt.where(
                or_(
                    Shipment.updated_at > last_updated,
                    and_(Shipment.updated_at == last_updated, Shipment.job_ref > last_ref),
                )
            )
    else:
        stmt = stmt.order_by(Shipment.created_at.desc())
    if status:
        stmt = stmt.where(Shipment.status == status)
    if kind:
        stmt = stmt.where(Shipment.type == kind)
    if customer:
        stmt = stmt.where(Shipment.cust.ilike(f"%{customer.strip()}%"))
    if updated_since:
        stmt = stmt.where(Shipment.updated_at >= updated_since)

    if keyset:
        rows = list(db.scalars(stmt.limit(limit + 1)))
        if len(rows) > limit:
            rows = rows[:limit]
            if next_cursor_out is not None:
                next_cursor_out.append(encode_job_cursor(rows[-1]))
        return [serialize_job(r) for r in rows]
    rows = list(db.scalars(stmt.limit(limit)))
    return [serialize_job(r) for r in rows]


def get_job_by_ref(db: Session, job_ref: str, actor: User | None = None) -> JobOut:
    sh = db.scalar(
        select(Shipment)
        .where((Shipment.job_ref == job_ref) | (Shipment.ref == job_ref))
        .options(selectinload(Shipment.truck).selectinload(Truck.driver))
    )
    if not sh:
        raise AppError("not_found", f"Job {job_ref} not found.", 404)
    require_assigned_driver(sh, actor)
    return serialize_job(sh)


def get_job_legs(db: Session, job_ref: str, actor: User | None = None) -> list[JobLegOut]:
    sh = db.scalar(
        select(Shipment)
        .where((Shipment.job_ref == job_ref) | (Shipment.ref == job_ref))
        .options(selectinload(Shipment.legs), selectinload(Shipment.truck).selectinload(Truck.driver))
    )
    if not sh:
        raise AppError("not_found", f"Job {job_ref} not found.", 404)
    require_assigned_driver(sh, actor)
    return [JobLegOut.model_validate(leg) for leg in sh.legs]


def get_job_events(db: Session, job_ref: str, actor: User | None = None) -> list[TrackingEventOut]:
    sh = db.scalar(
        select(Shipment)
        .where((Shipment.job_ref == job_ref) | (Shipment.ref == job_ref))
        .options(selectinload(Shipment.events), selectinload(Shipment.truck).selectinload(Truck.driver))
    )
    if not sh:
        raise AppError("not_found", f"Job {job_ref} not found.", 404)
    require_assigned_driver(sh, actor)
    return [TrackingEventOut.model_validate(e) for e in sh.events]


def create_job(db: Session, body: JobCreate, actor: User | None = None) -> JobOut:
    job_ref = get_next_job_ref(db)
    legacy_ref = f"JOB-{uuid.uuid4().hex[:6].upper()}"

    # Link/create customer
    cust = db.query(Customer).filter(Customer.name == body.customer_name.strip()).first()
    if not cust:
        cust = Customer(name=body.customer_name.strip())
        db.add(cust)
        db.flush()

    region = PORTS.get(body.port)
    sh = Shipment(
        ref=legacy_ref,
        job_ref=job_ref,
        type=body.type,
        status="Ordered",
        cust=body.customer_name.strip(),
        customer_id=cust.id,
        origin=body.origin.strip(),
        dest=body.destination.strip(),
        port=body.port.strip(),
        region=region,
        cargo=body.cargo.strip(),
        hs=body.hs.strip(),
        container_no=body.container_no or "",
        gstin=body.gstin,
        eway_bill_no=body.eway_bill_no,
        eway_generated_at=body.eway_generated_at[:32],
        truck_type=body.truck_type,
        eta=body.eta,
        actual="",
        delay=0,
        flags=[],
        notes=[],
        history=[{"t": now_iso(), "e": f"Job created via API ({job_ref})"}],
    )
    db.add(sh)
    db.flush()

    # Create initial leg
    leg = ShipmentLeg(
        shipment_id=sh.id,
        seq=1,
        from_node=body.origin.strip(),
        to_node=body.destination.strip(),
        distance_km=150,
        planned_start=datetime.now(UTC),
    )
    db.add(leg)
    db.flush()

    # Outbox event
    enqueue_outbox_event(
        db,
        event_type="job.created",
        job_ref=job_ref,
        data={
            "job_ref": job_ref,
            "customer_name": sh.cust,
            "type": sh.type,
            "origin": sh.origin,
            "destination": sh.dest,
            "port": sh.port,
            "container_no": body.container_no,
            "cargo": sh.cargo,
            "eta": sh.eta,
        },
    )

    log_audit(db, actor, "job.create", "shipment", job_ref, None, {"job_ref": job_ref, "cust": sh.cust})
    db.commit()
    db.refresh(sh)
    return serialize_job(sh)


def assign_truck_to_job(
    db: Session,
    job_ref: str,
    truck_id: str,
    force: bool = False,
    actor: User | None = None,
    region_override: bool = False,
    region_override_reason: str = "",
) -> JobOut:
    sh = db.scalar(
        select(Shipment)
        .where((Shipment.job_ref == job_ref) | (Shipment.ref == job_ref))
        .options(selectinload(Shipment.truck))
    )
    if not sh:
        raise AppError("not_found", f"Job {job_ref} not found.", 404)

    # Use existing fleet assignment logic
    assign_truck(db, sh.ref, truck_id, force, actor, region_override, region_override_reason)
    db.refresh(sh)

    # Ensure leg has truck & driver linked
    if sh.legs and sh.truck:
        leg = sh.legs[0]
        leg.truck_id = sh.truck.id
        leg.driver_id = sh.truck.driver.id if sh.truck.driver else None

    # Outbox event
    enqueue_outbox_event(
        db,
        event_type="truck.assigned",
        job_ref=sh.job_ref,
        data={
            "job_ref": sh.job_ref,
            "truck_id": truck_public_id(sh.truck) if sh.truck else "",
            "truck_name": sh.truck_name,
            "truck_class": sh.truck.cat if sh.truck else "",
            "driver_name": sh.truck.driver.name if sh.truck and sh.truck.driver else "",
            "driver_phone": sh.truck.driver.phone if sh.truck and sh.truck.driver else "",
            "assigned_at": now_iso(),
        },
    )
    db.commit()
    return serialize_job(sh)


ROAD_EVENT_TYPES = {"road_leg.delayed", "truck.arrived_consignee", "truck.compliance_issue"}


def _road_event_data(event_type: str, payload: dict[str, Any], occurred: datetime) -> tuple[dict[str, Any], str]:
    """Build the outbound data block for a driver/road event, filling the fields Fortline's contract requires."""
    p = payload or {}
    loc = p.get("location")
    location = {"lat": loc["lat"], "lng": loc["lng"]} if isinstance(loc, dict) and "lat" in loc and "lng" in loc else None
    note = str(p.get("note") or "").strip()
    if event_type == "road_leg.delayed":
        data: dict[str, Any] = {"reason": str(p.get("reason") or note or "Delay reported on the road leg")}
        if p.get("revised_eta"):
            data["revised_eta"] = p["revised_eta"]
        if location:
            data["location"] = location
        return data, f"Road leg delayed: {data['reason']}"
    if event_type == "truck.arrived_consignee":
        data = {
            "consignee_address": str(p.get("consignee_address") or note or "Consignee address not recorded"),
            "arrived_at": str(p.get("arrived_at") or occurred.isoformat().replace("+00:00", "Z")),
        }
        if location:
            data["location"] = location
        return data, "Truck arrived at consignee"
    severity = p.get("severity") if p.get("severity") in {"warning", "critical"} else "warning"
    data = {
        "issue_type": str(p.get("issue_type") or "other"),
        "severity": severity,
        "description": str(p.get("description") or note or "Compliance issue reported"),
    }
    return data, f"Compliance issue ({severity}): {data['description']}"


def record_tracking_event(
    db: Session,
    job_ref: str,
    body: TrackingEventCreate,
    actor: User | None = None,
) -> TrackingEventOut:
    sh = db.scalar(
        select(Shipment)
        .where((Shipment.job_ref == job_ref) | (Shipment.ref == job_ref))
        .options(selectinload(Shipment.legs), selectinload(Shipment.truck).selectinload(Truck.driver))
    )
    if not sh:
        raise AppError("not_found", f"Job {job_ref} not found.", 404)
    require_assigned_driver(sh, actor)

    if body.idempotency_key:
        existing = db.scalar(
            select(TrackingEvent).where(TrackingEvent.idempotency_key == body.idempotency_key)
        )
        if existing:
            return TrackingEventOut.model_validate(existing)

    occurred = body.occurred_at or datetime.now(UTC)
    leg_id = sh.legs[0].id if sh.legs else None

    event = TrackingEvent(
        shipment_id=sh.id,
        leg_id=leg_id,
        job_ref=sh.job_ref,
        type=body.type,
        occurred_at=occurred,
        source=body.source,
        payload=body.payload,
        idempotency_key=body.idempotency_key,
    )
    db.add(event)

    # Map driver/road operational events to shipment status & outbound events
    if body.type == "truck.departed_pickup":
        sh.status = "In transit"
        sh.history = [{"t": now_iso(), "e": "Truck departed pickup"}] + list(sh.history or [])
        enqueue_outbox_event(db, "truck.departed_pickup", sh.job_ref, body.payload)
    elif body.type == "container.gated_in_port":
        sh.status = "Delivered" if sh.type == "Export" else "Customs"
        sh.history = [{"t": now_iso(), "e": "Container gated in at port"}] + list(sh.history or [])
        enqueue_outbox_event(db, "container.gated_in_port", sh.job_ref, body.payload)
    elif body.type == "delivery.completed":
        sh.status = "Delivered"
        sh.actual = occurred.date().isoformat()
        sh.delay = compute_delay("Delivered", sh.actual, sh.eta)
        sh.history = [{"t": now_iso(), "e": "Delivery completed"}] + list(sh.history or [])
        release_shipment_truck(db, sh.ref, "delivery completed", actor, commit=False)
        enqueue_outbox_event(db, "delivery.completed", sh.job_ref, body.payload)
    elif body.type == "pod.uploaded":
        sh.history = [{"t": now_iso(), "e": "Proof of Delivery uploaded"}] + list(sh.history or [])
        enqueue_outbox_event(db, "pod.uploaded", sh.job_ref, body.payload)

    if body.type in ROAD_EVENT_TYPES:
        road_data, road_note = _road_event_data(body.type, body.payload, occurred)
        sh.history = [{"t": now_iso(), "e": road_note}] + list(sh.history or [])
        enqueue_outbox_event(db, body.type, sh.job_ref, road_data)

    db.commit()
    db.refresh(event)
    return TrackingEventOut.model_validate(event)


def list_available_trucks(
    db: Session,
    region: str | None = None,
    truck_class: str | None = None,
) -> list[AvailableTruckOut]:
    repo = TruckRepository(db)
    trucks = repo.list_all()
    available: list[AvailableTruckOut] = []
    for t in trucks:
        if t.status != "Available" or t.assign is not None:
            continue
        if region and t.region != region:
            continue
        if truck_class and t.cat != truck_class:
            continue
        drv = t.driver
        available.append(
            AvailableTruckOut(
                id=truck_public_id(t),
                name=t.name,
                cat=t.cat,
                cap=t.cap,
                region=t.region,
                status=t.status,
                driver_name=drv.name if drv else "",
                driver_phone=drv.phone if drv else "",
            )
        )
    return available


def create_pickup_request(
    db: Session,
    body: PickupRequestCreate,
    actor: User | None = None,
) -> PickupRequestOut:
    sh = db.scalar(
        select(Shipment).where((Shipment.job_ref == body.job_ref) | (Shipment.ref == body.job_ref))
    )
    if not sh:
        raise AppError("not_found", f"Job {body.job_ref} not found.", 404)

    req = PickupRequest(
        job_ref=sh.job_ref,
        container_no=body.container_no.strip(),
        from_node=body.from_node.strip(),
        to_address=body.to_address.strip(),
        status="pending",
        requested_by_system=body.requested_by_system,
        requested_at=datetime.now(UTC),
    )
    db.add(req)
    sh.history = [
        {"t": now_iso(), "e": f"Pickup requested for container {body.container_no}"}
    ] + list(sh.history or [])
    log_audit(
        db,
        actor,
        "pickup_request.create",
        "pickup_request",
        sh.job_ref,
        None,
        {"container_no": req.container_no, "from_node": req.from_node},
    )
    db.commit()
    db.refresh(req)
    return PickupRequestOut.model_validate(req)


FORTLINE_NOTES = {
    "exception.opened": lambda d: f"Fortline exception opened ({d.get('severity', '-')}): {d.get('category', '-')} - {d.get('description', '')}".strip(),
    "exception.resolved": lambda d: f"Fortline exception resolved: {d.get('resolution', '')}".strip(),
    "document.approved": lambda d: f"Fortline document approved ({d.get('kind') or d.get('document_id', '-')}) by {d.get('approved_by', '-')}",
    "cutoff.at_risk": lambda d: "Fortline warning: port gate cut-off at risk. Prioritise road dispatch.",
    "free_days.running_out": lambda d: "Fortline warning: free days running out. Urgent pickup needed.",
    "vessel.departed": lambda d: f"Fortline: vessel departed ({d.get('vessel_name') or d.get('vessel') or 'vessel'})",
}


def handle_inbound_fortline_event(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    event_id_str = payload.get("event_id")
    event_type = payload.get("event_type")
    job_ref = payload.get("job_ref")
    data = payload.get("data") or {}

    if not event_id_str or not event_type or not job_ref:
        raise AppError("invalid_event", "Missing required envelope fields.", 422)

    event_id = uuid.UUID(event_id_str)

    # Dedupe by event_id
    existing = db.scalar(select(InboundEvent).where(InboundEvent.event_id == event_id))
    if existing:
        return {"status": "deduplicated", "event_id": str(event_id), "status_code": existing.status}

    inbound = InboundEvent(
        event_id=event_id,
        event_type=event_type,
        job_ref=job_ref,
        payload=payload,
        status="processed",
        received_at=datetime.now(UTC),
    )
    db.add(inbound)

    sh = db.scalar(
        select(Shipment).where((Shipment.job_ref == job_ref) | (Shipment.ref == job_ref))
    )
    if not sh:
        inbound.status = "ignored"
        inbound.error = f"Shipment/Job {job_ref} not found."
        db.commit()
        return {"status": "ignored", "reason": inbound.error}

    # Handle domain logic for inbound events
    # Ensure out-of-order events don't move delivered or advanced state backwards
    occurred_at_str = payload.get("occurred_at")
    occurred_at = datetime.fromisoformat(occurred_at_str.replace("Z", "+00:00")) if occurred_at_str else datetime.now(UTC)

    if event_type == "container.released":
        container_no = data.get("container_no") or getattr(sh, "container_no", "BOX-1")
        pickup = PickupRequest(
            job_ref=sh.job_ref,
            container_no=container_no,
            from_node=data.get("terminal_node") or sh.port,
            to_address=sh.dest,
            status="pending",
            requested_by_system="fortline",
            requested_at=occurred_at,
        )
        db.add(pickup)
        sh.history = [
            {"t": now_iso(), "e": f"Container {container_no} released by Fortline. Pickup request created."}
        ] + list(sh.history or [])
    elif event_type == "shipment.held":
        if sh.status != "Delivered":
            sh.held_from = sh.status
            sh.status = "Held"
            reason = data.get("reason", "Customs / carrier hold")
            sh.history = [
                {"t": now_iso(), "e": f"Shipment held from Fortline: {reason}"}
            ] + list(sh.history or [])
    elif event_type == "shipment.customs_cleared":
        if sh.status != "Delivered":
            if sh.status in {"Held", "Customs", "Documentation", "Ordered"}:
                sh.status = "In transit" if sh.truck_id else "Ordered"
                sh.held_from = None
            sh.history = [{"t": now_iso(), "e": "Customs cleared notification from Fortline"}] + list(
                sh.history or []
            )

    elif event_type in FORTLINE_NOTES:
        # Informational events from Fortline: show them in the shipment's history instead of dropping them.
        sh.history = [{"t": now_iso(), "e": FORTLINE_NOTES[event_type](data)}] + list(sh.history or [])

    log_audit(
        db,
        None,
        f"inbound.{event_type}",
        "shipment",
        sh.job_ref,
        None,
        {"event_id": str(event_id), "event_type": event_type},
    )
    db.commit()
    return {"status": "processed", "event_id": str(event_id), "job_ref": sh.job_ref}
