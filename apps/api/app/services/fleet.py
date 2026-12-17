import threading
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.models.core import AssignmentHistory, Driver, Maintenance, Shipment, Truck, User
from app.repositories.core import ShipmentRepository, TruckRepository
from app.schemas.core import (
    ActionMessage,
    DriverOut,
    HistoryEntry,
    MaintCreate,
    MaintOut,
    TruckCreate,
    TruckOut,
    TruckUpdate,
)
from app.services.audit import log_audit
from app.services.fleet_rules import check_assignment_compatibility, parse_capacity_tonnes
from app.services.rules import (
    TRUCK_CATEGORIES,
    now_iso,
    validate_driver_input,
    validate_maintenance_input,
)


def truck_public_id(truck: Truck) -> str:
    return truck.legacy_id or str(truck.id)


def serialize_truck(truck: Truck) -> TruckOut:
    drv = truck.driver
    return TruckOut(
        id=truck_public_id(truck),
        name=truck.name,
        cat=truck.cat,
        cap=truck.cap,
        kind=truck.kind,
        src=truck.src,
        thumb=truck.thumb,
        make=truck.make,
        vehicleRegistration=truck.vehicle_registration,
        status=truck.status,
        region=truck.region,
        job=truck.job,
        sample=truck.sample,
        driver=DriverOut(
            user_id=drv.user_id if drv else None,
            name=drv.name if drv else "",
            phone=drv.phone if drv else "",
            license=drv.license if drv else "",
        ),
        assign=truck.assign,
        maint=[
            MaintOut(
                id=str(m.id),
                date=m.date,
                type=m.type,
                status=m.status,
                notes=m.notes,
                cost=m.cost,
            )
            for m in truck.maint_records
        ],
        log=[HistoryEntry(**x) for x in (truck.log or [])],
    )


def _append_truck_log(truck: Truck, entry: str) -> None:
    truck.log = [{"t": now_iso(), "e": entry}] + list(truck.log or [])


def _record_assignment(
    db: Session,
    sh: Shipment,
    truck: Truck,
    action: str,
    reason: str,
    actor: User | None,
    override: dict[str, str] | None = None,
) -> None:
    db.add(
        AssignmentHistory(
            ref=sh.ref,
            job_ref=sh.job_ref,
            truck_id=truck_public_id(truck),
            truck_name=truck.name,
            driver_name=truck.driver.name if truck.driver else "",
            action=action,
            reason=reason[:255],
            actor_id=str(actor.id) if actor else None,
            region_override=override is not None,
            truck_region=(override or {}).get("truck_region", ""),
            shipment_region=(override or {}).get("shipment_region", ""),
        )
    )


def _unlink_shipment(sh: Shipment, why: str) -> None:
    sh.truck_id = None
    sh.truck_name = ""
    sh.history = [{"t": now_iso(), "e": why}] + list(sh.history or [])


def list_trucks(db: Session, actor: User | None = None) -> list[TruckOut]:
    trucks = TruckRepository(db).list_all()
    if actor is not None and actor.role == "driver":
        trucks = [t for t in trucks if t.driver and t.driver.user_id == actor.id]
    return [serialize_truck(t) for t in trucks]


def create_truck(db: Session, body: TruckCreate, actor: User | None) -> TruckOut:
    if body.cat not in TRUCK_CATEGORIES:
        raise AppError("invalid_category", f"Unknown truck category: {body.cat}", 422)
    if body.cap.strip() and parse_capacity_tonnes(body.cap) is None:
        raise AppError("invalid_capacity", "Capacity must be a number of tonnes, e.g. 20 t.", 422)
    truck = Truck(
        name=body.name.strip(),
        cat=body.cat,
        cap=body.cap.strip(),
        kind=body.kind,
        src=body.src,
        thumb=body.thumb,
        make=body.make.strip(),
        vehicle_registration=body.vehicleRegistration.strip().upper(),
        status=body.status,
        region=body.region,
        job=body.job.strip(),
        sample=False,
        assign=None,
        log=[{"t": now_iso(), "e": "Added to fleet"}],
    )
    repo = TruckRepository(db)
    repo.create(truck)
    db.add(Driver(truck_id=truck.id, name="", phone="", license=""))
    db.flush()
    log_audit(db, actor, "truck.create", "truck", truck_public_id(truck), None, {"name": truck.name})
    db.commit()
    db.refresh(truck)
    return serialize_truck(truck)


def update_truck(
    db: Session, truck_id: str, body: TruckUpdate, actor: User | None
) -> TruckOut:
    repo = TruckRepository(db)
    truck = repo.get_by_any_id(truck_id)
    if not truck:
        raise AppError("not_found", "Truck not found.", 404)
    before = {"status": truck.status, "region": truck.region, "job": truck.job, "vehicleRegistration": truck.vehicle_registration}
    ns = body.status if body.status is not None else truck.status
    nr = body.region if body.region is not None else truck.region
    if truck.assign and ns != "In use":
        ref = truck.assign.get("ref", "its shipment")
        raise AppError(
            "truck_assigned",
            f"Release this truck from {ref} before changing its status.",
            400,
        )
    if truck.status != ns or truck.region != nr:
        msg = f"Status {truck.status} → {ns}"
        if truck.region != nr:
            msg += f"; region {truck.region} → {nr}"
        _append_truck_log(truck, msg)
    truck.status = ns
    truck.region = nr
    if body.vehicleRegistration is not None:
        truck.vehicle_registration = body.vehicleRegistration.strip().upper()
    if body.job is not None:
        truck.job = body.job.strip()
    after = {"status": truck.status, "region": truck.region, "job": truck.job, "vehicleRegistration": truck.vehicle_registration}
    log_audit(db, actor, "truck.update", "truck", truck_public_id(truck), before, after)
    db.commit()
    db.refresh(truck)
    return serialize_truck(truck)


def delete_truck(db: Session, truck_id: str, actor: User | None) -> ActionMessage:
    repo = TruckRepository(db)
    truck = repo.get_by_any_id(truck_id)
    if not truck:
        raise AppError("not_found", "Truck not found.", 404)
    if truck.assign:
        ref = truck.assign.get("ref")
        if ref:
            sh = ShipmentRepository(db).get_by_ref(ref)
            if sh:
                _unlink_shipment(sh, f"Vehicle removed: {truck.name}")
    pid = truck_public_id(truck)
    log_audit(db, actor, "truck.delete", "truck", pid, {"name": truck.name}, None)
    repo.delete(truck)
    db.commit()
    return ActionMessage(ok=True, msg="Truck removed.")


# SQLite (development/tests only) has no row locks, so assignments are serialised in-process there.
_SQLITE_ASSIGN_LOCK = threading.Lock()


def assign_truck(
    db: Session,
    ref: str,
    truck_id: str,
    force: bool,
    actor: User | None,
    region_override: bool = False,
    region_override_reason: str = "",
) -> ActionMessage:
    if db.get_bind().dialect.name == "postgresql":
        return _assign_truck(db, ref, truck_id, force, actor, region_override, region_override_reason)
    with _SQLITE_ASSIGN_LOCK:
        return _assign_truck(db, ref, truck_id, force, actor, region_override, region_override_reason)


def _assign_truck(
    db: Session,
    ref: str,
    truck_id: str,
    force: bool,
    actor: User | None,
    region_override: bool = False,
    region_override_reason: str = "",
) -> ActionMessage:
    s_repo = ShipmentRepository(db)
    t_repo = TruckRepository(db)
    sh = s_repo.get_by_ref(ref)
    if not sh:
        raise AppError("not_found", "Shipment not found.", 404)
    truck = t_repo.get_by_any_id(truck_id)
    if not truck:
        raise AppError("not_found", "Truck not found.", 404)
    # Serialize assignment decisions for this shipment and truck on PostgreSQL. The JSON
    # assignment marker cannot itself express a relational uniqueness constraint.
    # Lock order is always shipment, then truck, so two concurrent assignments cannot deadlock.
    sh = db.scalar(select(Shipment).where(Shipment.id == sh.id).with_for_update()) or sh
    truck = db.scalar(
        select(Truck)
        .where(Truck.id == truck.id)
        .options(selectinload(Truck.driver), selectinload(Truck.maint_records))
        .with_for_update()
        .execution_options(populate_existing=True)
    ) or truck
    db.refresh(sh)
    if sh.status == "Delivered":
        raise AppError("shipment_delivered", f"{ref} is already delivered.", 400)
    if truck.status == "Maintenance" or any(m.status == "In progress" for m in truck.maint_records):
        raise AppError("truck_maintenance", f"{truck.name} is in maintenance.", 400)
    if truck.assign and truck.assign.get("ref") == ref and sh.truck_id == truck.id:
        raise AppError("already_assigned", f"{truck.name} is already assigned to {ref}.", 400)
    if truck.assign and not force:
        old_ref = truck.assign.get("ref", "")
        raise AppError(
            "truck_busy",
            f"{truck.name} is already assigned to {old_ref}. Use Reassign.",
            400,
        )
    if not truck.assign and truck.status != "Available":
        raise AppError(
            "truck_unavailable",
            f"{truck.name} is marked in use for another job. Set it to Available first.",
            400,
        )
    # Another shipment may still point at this truck (stale marker): that is a conflict too.
    other = db.scalar(
        select(Shipment).where(Shipment.truck_id == truck.id, Shipment.id != sh.id, Shipment.status != "Delivered")
    )
    if other and not force:
        raise AppError("truck_busy", f"{truck.name} is already assigned to {other.ref}. Use Reassign.", 409)
    # A driver account can belong to one truck only, so a driver cannot be double-booked; guard it
    # anyway in case data was imported without the unique constraint.
    if truck.driver and truck.driver.user_id:
        clash = db.scalar(
            select(Driver).where(Driver.user_id == truck.driver.user_id, Driver.id != truck.driver.id)
        )
        if clash:
            raise AppError("driver_conflict", "This driver account is linked to more than one truck.", 409)
    override = check_assignment_compatibility(sh, truck, actor, region_override, region_override_reason)

    if sh.truck_id and sh.truck_id != truck.id:
        old_truck = t_repo.get_by_any_id(str(sh.truck_id))
        if old_truck:
            old_truck.assign = None
            old_truck.status = "Available"
            old_truck.job = ""
            _append_truck_log(old_truck, f"Replaced on {ref} by {truck.name}")
            _record_assignment(db, sh, old_truck, "released", f"replaced by {truck.name}", actor)

    if truck.assign and truck.assign.get("ref") != ref:
        old_sh = s_repo.get_by_ref(str(truck.assign["ref"]))
        if old_sh:
            _unlink_shipment(old_sh, f"{truck.name} was reassigned to {ref}")

    was_reassign = bool(sh.truck_id and sh.truck_id != truck.id) or bool(
        truck.assign and truck.assign.get("ref") != ref
    )
    truck.assign = {"ref": ref, "at": now_iso()}
    truck.status = "In use"
    truck.job = f"{ref} · {sh.origin} → {sh.dest}"
    _append_truck_log(truck, f"Assigned to {ref} ({sh.cust})")

    drv_name = truck.driver.name if truck.driver else ""
    sh.truck_id = truck.id
    sh.truck_name = truck.name
    sh.history = [
        {
            "t": now_iso(),
            "e": f"Vehicle assigned: {truck.name}" + (f" (driver {drv_name})" if drv_name else ""),
        }
    ] + list(sh.history or [])

    _record_assignment(
        db,
        sh,
        truck,
        "reassigned" if was_reassign else "assigned",
        (override["reason"] if override else ("force" if force else "")),
        actor,
        override,
    )
    log_audit(
        db,
        actor,
        "truck.assign",
        "shipment",
        ref,
        None,
        {
            "truck_id": truck_public_id(truck),
            "truck_name": truck.name,
            "force": force,
            **(
                {
                    "region_override": True,
                    "truck_region": override["truck_region"],
                    "shipment_region": override["shipment_region"],
                    "reason": override["reason"],
                }
                if override
                else {}
            ),
        },
    )
    db.commit()
    return ActionMessage(ok=True, msg=f"{truck.name} assigned to {ref}.")


def release_shipment_truck(
    db: Session,
    ref: str,
    why: str,
    actor: User | None,
    commit: bool = True,
) -> ActionMessage:
    s_repo = ShipmentRepository(db)
    t_repo = TruckRepository(db)
    sh = s_repo.get_by_ref(ref)
    if not sh or not sh.truck_id:
        if sh and sh.truck_id:
            _unlink_shipment(sh, "Vehicle link cleared")
            if commit:
                db.commit()
        return ActionMessage(ok=False, msg="No vehicle assigned.")
    truck = t_repo.get_by_any_id(str(sh.truck_id))
    if not truck:
        _unlink_shipment(sh, "Vehicle link cleared")
        if commit:
            db.commit()
        return ActionMessage(ok=False, msg="No vehicle assigned.")
    return _release_truck_internal(db, truck, sh, why, actor, commit=commit)


def release_truck(
    db: Session,
    truck_id: str,
    why: str,
    actor: User | None,
) -> ActionMessage:
    t_repo = TruckRepository(db)
    truck = t_repo.get_by_any_id(truck_id)
    if not truck:
        raise AppError("not_found", "Truck not found.", 404)
    if not truck.assign:
        raise AppError("not_assigned", "This truck has no active assignment.", 400)
    ref = str(truck.assign["ref"])
    sh = ShipmentRepository(db).get_by_ref(ref)
    return _release_truck_internal(db, truck, sh, why, actor, commit=True)


def _release_truck_internal(
    db: Session,
    truck: Truck,
    sh: Shipment | None,
    why: str,
    actor: User | None,
    commit: bool = True,
) -> ActionMessage:
    ref = str(truck.assign["ref"]) if truck.assign else (sh.ref if sh else "")
    suffix = f" ({why})" if why else ""
    truck.assign = None
    truck.status = "Available"
    truck.job = ""
    _append_truck_log(truck, f"Released from {ref}{suffix}")
    if sh:
        _record_assignment(db, sh, truck, "released", why, actor)
        _unlink_shipment(sh, f"Vehicle released: {truck.name}{suffix}")
    log_audit(
        db,
        actor,
        "truck.release",
        "truck",
        truck_public_id(truck),
        {"ref": ref},
        {"status": "Available"},
    )
    if commit:
        db.commit()
    return ActionMessage(ok=True, msg=f"{truck.name} released from {ref}.")


def save_driver(
    db: Session,
    truck_id: str,
    name: str,
    phone: str,
    license_no: str,
    actor: User | None,
    user_id: uuid.UUID | None = None,
) -> TruckOut:
    repo = TruckRepository(db)
    truck = repo.get_by_any_id(truck_id)
    if not truck:
        raise AppError("not_found", "Truck not found.", 404)
    n, p, lic = name.strip(), phone.strip(), license_no.strip()
    errors = validate_driver_input(n, p, lic)
    if errors:
        raise AppError("validation_error", " ".join(errors), 422)
    drv = repo.get_or_create_driver(truck)
    if user_id is not None:
        account = db.get(User, user_id)
        if account is None or account.role != "driver":
            raise AppError("invalid_driver_user", "user_id must belong to a user with the driver role.", 422)
        if not account.active:
            raise AppError("invalid_driver_user", "The linked driver account is deactivated.", 422)
        clash = db.scalar(select(Driver).where(Driver.user_id == user_id, Driver.id != drv.id))
        if clash:
            raise AppError("driver_user_taken", "That driver account is already linked to another truck.", 409)
    before = {"name": drv.name, "phone": drv.phone, "license": drv.license}
    if drv.name != n:
        _append_truck_log(truck, f"Driver: {drv.name or 'none'} → {n or 'none'}")
    drv.name = n
    drv.phone = p
    drv.license = lic
    drv.user_id = user_id
    log_audit(
        db,
        actor,
        "driver.save",
        "truck",
        truck_public_id(truck),
        before,
        {"name": n, "phone": p, "license": lic},
    )
    db.commit()
    db.refresh(truck)
    return serialize_truck(truck)


def add_maintenance(
    db: Session, truck_id: str, body: MaintCreate, actor: User | None
) -> TruckOut:
    repo = TruckRepository(db)
    truck = repo.get_by_any_id(truck_id)
    if not truck:
        raise AppError("not_found", "Truck not found.", 404)
    errors = validate_maintenance_input(
        body.date.strip(),
        body.type.strip(),
        body.status.strip(),
        body.notes.strip(),
        body.cost.strip(),
        is_assigned=truck.assign is not None,
        truck_name=truck.name,
        assign_ref=str(truck.assign["ref"]) if truck.assign else None,
    )
    if errors:
        raise AppError("validation_error", " ".join(errors), 422)
    maint = Maintenance(
        truck_id=truck.id,
        date=body.date.strip(),
        type=body.type.strip(),
        status=body.status.strip(),
        notes=body.notes.strip(),
        cost=body.cost.strip(),
    )
    repo.add_maintenance(maint)
    if maint.status == "In progress":
        truck.status = "Maintenance"
    _append_truck_log(truck, f"Maintenance {maint.status.lower()}: {maint.type} ({maint.date})")
    log_audit(
        db,
        actor,
        "maintenance.create",
        "truck",
        truck_public_id(truck),
        None,
        {"type": maint.type, "status": maint.status, "date": maint.date},
    )
    db.commit()
    db.refresh(truck)
    return serialize_truck(truck)


def update_maintenance_status(
    db: Session,
    truck_id: str,
    maint_id: str,
    new_status: str,
    actor: User | None,
) -> TruckOut:
    repo = TruckRepository(db)
    truck = repo.get_by_any_id(truck_id)
    if not truck:
        raise AppError("not_found", "Truck not found.", 404)
    maint = repo.get_maintenance(truck.id, maint_id)
    if not maint:
        raise AppError("not_found", "Record not found.", 404)
    if new_status == "In progress" and truck.assign:
        raise AppError(
            "truck_assigned",
            f"Release {truck.name} from {truck.assign.get('ref')} before starting maintenance.",
            400,
        )
    before: dict[str, Any] = {"status": maint.status, "truck_status": truck.status}
    maint.status = new_status
    if new_status == "In progress":
        truck.status = "Maintenance"
    elif new_status == "Done" and truck.status == "Maintenance":
        still_active = any(m.status == "In progress" and m.id != maint.id for m in truck.maint_records)
        if not still_active:
            truck.status = "Available"
    _append_truck_log(truck, f"Maintenance {new_status.lower()}: {maint.type}")
    log_audit(
        db,
        actor,
        "maintenance.update",
        "truck",
        truck_public_id(truck),
        before,
        {"status": maint.status, "truck_status": truck.status},
    )
    db.commit()
    db.refresh(truck)
    return serialize_truck(truck)


def provision_driver_account(
    db: Session, truck_id: str, email: str, actor: User | None, password: str | None = None
) -> tuple[TruckOut, str]:
    """Create a driver login (role driver) and link it to the truck's driver record.

    Returns the truck and the one-time password (generated when none is supplied). The password is
    never stored in clear text or written to the audit log.
    """
    import secrets

    from app.core.security import hash_password
    from app.repositories.core import UserRepository

    repo = TruckRepository(db)
    truck = repo.get_by_any_id(truck_id)
    if not truck:
        raise AppError("not_found", "Truck not found.", 404)
    drv = repo.get_or_create_driver(truck)
    if not drv.name:
        raise AppError("driver_missing", "Save the driver's name, phone and licence before creating a login.", 422)
    if drv.user_id is not None:
        raise AppError("driver_has_account", "This driver already has a login.", 409)
    clean = email.strip().lower()
    users = UserRepository(db)
    if users.get_by_email(clean):
        raise AppError("duplicate_email", "A user with this email already exists.", 409)
    temp = password or secrets.token_urlsafe(12)
    if len(temp) < 8:
        raise AppError("weak_password", "Password must be at least 8 characters.", 422)
    user = User(email=clean, password_hash=hash_password(temp), role="driver", active=True)
    db.add(user)
    db.flush()
    drv.user_id = user.id
    _append_truck_log(truck, f"Driver login created for {drv.name}")
    log_audit(db, actor, "driver.provision", "truck", truck_public_id(truck), None, {"email": clean, "user_id": str(user.id)})
    db.commit()
    db.refresh(truck)
    return serialize_truck(truck), temp
