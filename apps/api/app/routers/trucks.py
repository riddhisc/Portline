from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.models.core import User
from app.schemas.core import (
    ActionMessage,
    AssignRequest,
    DriverOut,
    MaintCreate,
    MaintUpdate,
    TruckCreate,
    TruckOut,
    TruckUpdate,
)
from app.services import fleet as fleet_svc
from app.services.auth import get_current_user, require_role

router = APIRouter(prefix="/trucks", tags=["trucks"])


@router.get("", response_model=list[TruckOut])
def list_trucks(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TruckOut]:
    return fleet_svc.list_trucks(db)


@router.post("", response_model=TruckOut, status_code=201)
def create_truck(
    body: TruckCreate,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> TruckOut:
    return fleet_svc.create_truck(db, body, user)


@router.patch("/{truck_id}", response_model=TruckOut)
def update_truck(
    truck_id: str,
    body: TruckUpdate,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> TruckOut:
    return fleet_svc.update_truck(db, truck_id, body, user)


@router.delete("/{truck_id}", response_model=ActionMessage)
def delete_truck(
    truck_id: str,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ActionMessage:
    return fleet_svc.delete_truck(db, truck_id, user)


@router.post("/{truck_id}/assign", response_model=ActionMessage)
def assign_to_shipment(
    truck_id: str,
    body: AssignRequest,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ActionMessage:
    if not body.ref:
        raise AppError("validation_error", "ref is required.", 422)
    return fleet_svc.assign_truck(db, body.ref, truck_id, body.force, user)


@router.post("/{truck_id}/release", response_model=ActionMessage)
def release(
    truck_id: str,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ActionMessage:
    return fleet_svc.release_truck(db, truck_id, "", user)


@router.put("/{truck_id}/driver", response_model=TruckOut)
def save_driver(
    truck_id: str,
    body: DriverOut,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> TruckOut:
    return fleet_svc.save_driver(db, truck_id, body.name, body.phone, body.license, user, body.user_id)


@router.post("/{truck_id}/maintenance", response_model=TruckOut, status_code=201)
def add_maintenance(
    truck_id: str,
    body: MaintCreate,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> TruckOut:
    return fleet_svc.add_maintenance(db, truck_id, body, user)


@router.patch("/{truck_id}/maintenance/{maint_id}", response_model=TruckOut)
def set_maintenance_status(
    truck_id: str,
    maint_id: str,
    body: MaintUpdate,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> TruckOut:
    return fleet_svc.update_maintenance_status(db, truck_id, maint_id, body.status, user)
