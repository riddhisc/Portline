from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.core import Customer, Shipment, User
from app.repositories.core import ShipmentRepository
from app.schemas.core import (
    BulkImportResponse,
    HistoryEntry,
    NoteEntry,
    ShipmentCreate,
    ShipmentListResponse,
    ShipmentOut,
    ShipmentUpdate,
)
from app.services.audit import log_audit
from app.services.fleet import release_shipment_truck, truck_public_id
from app.services.jobs import get_next_job_ref
from app.services.outbox import ensure_job_created
from app.services.rules import (
    PORTS,
    apply_status_transition,
    compute_delay,
    compute_flags,
    needs_attention,
    now_iso,
    validate_shipment_edit,
)


def serialize_shipment(sh: Shipment) -> ShipmentOut:
    t_id = truck_public_id(sh.truck) if sh.truck else ""
    return ShipmentOut(
        ref=sh.ref,
        type=sh.type,
        status=sh.status,
        cust=sh.cust,
        contact=sh.contact,
        email=sh.email,
        phone=sh.phone,
        origin=sh.origin,
        dest=sh.dest,
        port=sh.port,
        region=sh.region,
        cargo=sh.cargo,
        hs=sh.hs,
        containerNo=sh.container_no,
        gstin=sh.gstin,
        ewayBillNo=sh.eway_bill_no,
        ewayGeneratedAt=sh.eway_generated_at,
        weight=sh.weight,
        pkgs=sh.pkgs,
        truckType=sh.truck_type,
        truckId=t_id,
        truckName=sh.truck_name,
        eta=sh.eta,
        actual=sh.actual,
        delay=sh.delay,
        heldFrom=sh.held_from,
        flags=list(sh.flags or []),
        notes=[NoteEntry(**n) for n in (sh.notes or [])],
        history=[HistoryEntry(**h) for h in (sh.history or [])],
    )


def list_shipments(
    db: Session,
    q: str = "",
    shipment_type: str = "All",
    status: str = "All",
    region: str = "All",
    needs_attn: bool = False,
    page: int = 1,
    page_size: int = 50,
    actor: User | None = None,
) -> ShipmentListResponse:
    rows = ShipmentRepository(db).list_all()
    if actor is not None and actor.role == "driver":
        rows = [r for r in rows if _driver_owns(r, actor)]
    ql = q.strip().lower()
    filtered: list[Shipment] = []
    for sh in rows:
        if shipment_type != "All" and sh.type != shipment_type:
            continue
        if status != "All" and sh.status != status:
            continue
        if region != "All" and (sh.region or "Unassigned") != region:
            continue
        if needs_attn:
            uploaded_kinds = {d.kind for d in (sh.documents or []) if d.deleted_at is None}
            if not needs_attention(
                sh.status, sh.eta, list(sh.flags or []), sh.type, uploaded_kinds
            ):
                continue
        if ql:
            hay = f"{sh.ref} {sh.cust} {sh.cargo} {sh.port} {sh.origin} {sh.dest}".lower()
            if ql not in hay:
                continue
        filtered.append(sh)

    total = len(filtered)
    start = max(0, (page - 1) * page_size)
    page_items = [serialize_shipment(s) for s in filtered[start : start + page_size]]
    return ShipmentListResponse(items=page_items, total=total, page=page, page_size=page_size)


def _driver_owns(sh: Shipment, actor: User) -> bool:
    return bool(sh.truck and sh.truck.driver and sh.truck.driver.user_id == actor.id)


def get_shipment(db: Session, ref: str, actor: User | None = None) -> ShipmentOut:
    sh = ShipmentRepository(db).get_by_ref(ref)
    # A driver asking for someone else's job gets the same 404 as a missing job (no existence oracle).
    if not sh or (actor is not None and actor.role == "driver" and not _driver_owns(sh, actor)):
        raise AppError("not_found", f"Shipment {ref} not found.", 404)
    return serialize_shipment(sh)


def _ensure_customer(db: Session, name: str) -> Customer:
    clean_name = name.strip()
    existing = db.query(Customer).filter(Customer.name == clean_name).first()
    if existing:
        return existing
    cust = Customer(name=clean_name)
    db.add(cust)
    db.flush()
    return cust


def create_shipment(db: Session, body: ShipmentCreate, actor: User | None) -> ShipmentOut:
    repo = ShipmentRepository(db)
    if repo.get_by_ref(body.ref):
        raise AppError("duplicate_ref", f"Shipment {body.ref} already exists.", 409)
    customer = _ensure_customer(db, body.cust)
    region = body.region if body.region is not None else PORTS.get(body.port)
    history = [h.model_dump() for h in body.history] or [
        {"t": now_iso(), "e": "Record created"}
    ]
    sh = Shipment(
        ref=body.ref.strip(),
        job_ref=get_next_job_ref(db),
        type=body.type,
        status=body.status,
        cust=body.cust.strip(),
        customer_id=customer.id,
        contact=body.contact,
        email=body.email,
        phone=body.phone,
        origin=body.origin,
        dest=body.dest,
        port=body.port,
        region=region,
        cargo=body.cargo,
        hs=body.hs,
        container_no=body.containerNo,
        gstin=body.gstin,
        eway_bill_no=body.ewayBillNo,
        eway_generated_at=body.ewayGeneratedAt,
        weight=body.weight,
        pkgs=body.pkgs,
        truck_type=body.truckType,
        eta=body.eta,
        actual=body.actual,
        delay=body.delay,
        held_from=body.heldFrom,
        flags=list(body.flags),
        notes=[n.model_dump() for n in body.notes],
        history=history,
    )
    repo.create(sh)
    ensure_job_created(db, sh)  # Maritera must hear job.created before any later event of this job
    log_audit(db, actor, "shipment.create", "shipment", sh.ref, None, {"ref": sh.ref, "cust": sh.cust})
    db.commit()
    db.refresh(sh)
    return serialize_shipment(sh)


def bulk_create_shipments(
    db: Session, items: list[ShipmentCreate], actor: User | None
) -> BulkImportResponse:
    repo = ShipmentRepository(db)
    existing_refs = {s.ref for s in repo.list_all()}
    added_refs: list[str] = []
    for item in items:
        ref = item.ref.strip()
        while ref in existing_refs:
            ref += "-2"
        existing_refs.add(ref)
        customer = _ensure_customer(db, item.cust)
        region = item.region if item.region is not None else PORTS.get(item.port)
        history = [h.model_dump() for h in item.history] or [
            {"t": now_iso(), "e": "Record created"}
        ]
        sh = Shipment(
            ref=ref,
            job_ref=get_next_job_ref(db),
            type=item.type,
            status=item.status,
            cust=item.cust.strip(),
            customer_id=customer.id,
            contact=item.contact,
            email=item.email,
            phone=item.phone,
            origin=item.origin,
            dest=item.dest,
            port=item.port,
            region=region,
            cargo=item.cargo,
            hs=item.hs,
            container_no=item.containerNo,
            gstin=item.gstin,
            eway_bill_no=item.ewayBillNo,
            eway_generated_at=item.ewayGeneratedAt,
            weight=item.weight,
            pkgs=item.pkgs,
            truck_type=item.truckType,
            eta=item.eta,
            actual=item.actual,
            delay=item.delay,
            held_from=item.heldFrom,
            flags=list(item.flags),
            notes=[n.model_dump() for n in item.notes],
            history=history,
        )
        repo.create(sh)
        ensure_job_created(db, sh)
        added_refs.append(ref)
    log_audit(
        db,
        actor,
        "shipment.bulk_import",
        "shipment",
        f"batch:{len(added_refs)}",
        None,
        {"added": len(added_refs)},
    )
    db.commit()
    return BulkImportResponse(added=len(added_refs), refs=added_refs)


def update_shipment(
    db: Session, ref: str, body: ShipmentUpdate, actor: User | None
) -> ShipmentOut:
    repo = ShipmentRepository(db)
    sh = repo.get_by_ref(ref)
    if not sh:
        raise AppError("not_found", f"Shipment {ref} not found.", 404)

    new_cust = body.cust if body.cust is not None else sh.cust
    new_email = body.email if body.email is not None else sh.email
    new_weight = body.weight if body.weight is not None else sh.weight
    new_pkgs = body.pkgs if body.pkgs is not None else sh.pkgs
    new_actual = body.actual if body.actual is not None else sh.actual

    errors = validate_shipment_edit(
        new_cust, new_email, new_weight, new_pkgs, new_actual, sh.status
    )
    if errors:
        raise AppError("validation_error", " ".join(errors), 422)

    field_map = [
        ("cust", "Customer", "cust"),
        ("contact", "Contact", "contact"),
        ("email", "Email", "email"),
        ("phone", "Phone", "phone"),
        ("origin", "Origin", "origin"),
        ("dest", "Destination", "dest"),
        ("port", "Port", "port"),
        ("cargo", "Cargo", "cargo"),
        ("hs", "HS code", "hs"),
        ("containerNo", "Container number", "container_no"),
        ("gstin", "GSTIN", "gstin"),
        ("ewayBillNo", "E-Way Bill number", "eway_bill_no"),
        ("ewayGeneratedAt", "E-Way Bill generated at", "eway_generated_at"),
        ("weight", "Weight (kg)", "weight"),
        ("pkgs", "Packages", "pkgs"),
        ("truckType", "Vehicle type", "truck_type"),
        ("eta", "ETA", "eta"),
        ("actual", "Actual delivery", "actual"),
    ]
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    history = list(sh.history or [])
    for schema_key, label, attr in field_map:
        nv = getattr(body, schema_key)
        if nv is None:
            continue
        nv_clean = nv.strip()
        ov = getattr(sh, attr) or ""
        if ov != nv_clean:
            before[schema_key] = ov
            after[schema_key] = nv_clean
            history.insert(
                0, {"t": now_iso(), "e": f"{label}: {ov or 'empty'} → {nv_clean or 'empty'}"}
            )
            setattr(sh, attr, nv_clean if schema_key != "eta" or nv_clean else None)

    sh.region = PORTS.get(sh.port)
    sh.delay = compute_delay(sh.status, sh.actual, sh.eta)
    sh.flags = compute_flags(list(sh.flags or []), sh.hs, sh.region, sh.eta)
    sh.history = history
    if after:
        log_audit(db, actor, "shipment.update", "shipment", ref, before, after)
    db.commit()
    db.refresh(sh)
    return serialize_shipment(sh)


def update_shipment_status(
    db: Session,
    ref: str,
    new_status: str,
    note: str,
    actor: User | None,
) -> ShipmentOut:
    repo = ShipmentRepository(db)
    sh = repo.get_by_ref(ref)
    if not sh:
        raise AppError("not_found", f"Shipment {ref} not found.", 404)
    if new_status == "Cancelled":
        raise AppError("use_cancel_endpoint", "Use the cancel action (with a reason) to cancel a job.", 400)
    if sh.status == "Cancelled":
        raise AppError("shipment_cancelled", f"{ref} is cancelled; its status can no longer change.", 409)
    before = {"status": sh.status, "actual": sh.actual, "heldFrom": sh.held_from}
    state: dict[str, Any] = {
        "status": sh.status,
        "actual": sh.actual,
        "eta": sh.eta,
        "port": sh.port,
        "hs": sh.hs,
        "heldFrom": sh.held_from,
        "flags": list(sh.flags or []),
        "history": list(sh.history or []),
    }
    ok, msg = apply_status_transition(state, new_status, note)
    if not ok:
        raise AppError("invalid_status_transition", msg, 400)

    sh.status = state["status"]
    sh.actual = state["actual"]
    sh.held_from = state["heldFrom"]
    sh.region = state["region"]
    sh.delay = state["delay"]
    sh.flags = state["flags"]
    sh.history = state["history"]

    if new_status == "Delivered" and sh.truck_id:
        release_shipment_truck(db, ref, "shipment delivered", actor, commit=False)

    log_audit(
        db,
        actor,
        "shipment.status",
        "shipment",
        ref,
        before,
        {"status": sh.status, "actual": sh.actual, "heldFrom": sh.held_from},
    )
    db.commit()
    db.refresh(sh)
    return serialize_shipment(sh)


def add_shipment_note(
    db: Session, ref: str, txt: str, actor: User | None
) -> ShipmentOut:
    repo = ShipmentRepository(db)
    sh = repo.get_by_ref(ref)
    if not sh:
        raise AppError("not_found", f"Shipment {ref} not found.", 404)
    clean_txt = txt.strip()
    if not clean_txt:
        raise AppError("validation_error", "Write a note first.", 422)
    sh.notes = [{"t": now_iso(), "txt": clean_txt}] + list(sh.notes or [])
    sh.history = [{"t": now_iso(), "e": "Note added"}] + list(sh.history or [])
    log_audit(db, actor, "shipment.note", "shipment", ref, None, {"txt": clean_txt})
    db.commit()
    db.refresh(sh)
    return serialize_shipment(sh)


def delete_shipment(db: Session, ref: str, actor: User | None) -> None:
    repo = ShipmentRepository(db)
    sh = repo.get_by_ref(ref)
    if not sh:
        raise AppError("not_found", f"Shipment {ref} not found.", 404)
    if sh.truck_id:
        release_shipment_truck(db, ref, "shipment deleted", actor, commit=False)
    log_audit(db, actor, "shipment.delete", "shipment", ref, {"ref": ref}, None)
    repo.delete(sh)
    db.commit()
