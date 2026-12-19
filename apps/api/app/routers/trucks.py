from fastapi import APIRouter, Depends, File, Header, Response, UploadFile
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.models.core import User
from app.routers.documents import get_storage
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
from app.services.jobs import check_and_store_idempotency
from app.services.storage import StorageBackend

router = APIRouter(prefix="/trucks", tags=["trucks"])


@router.get("", response_model=list[TruckOut])
def list_trucks(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TruckOut]:
    return fleet_svc.list_trucks(db, user)


@router.post("", response_model=TruckOut, status_code=201)
def create_truck(
    body: TruckCreate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> TruckOut:
    return check_and_store_idempotency(
        db, idempotency_key, f"POST /trucks {body.model_dump_json()}".encode(), lambda: fleet_svc.create_truck(db, body, user)
    )


@router.post("/{truck_id}/photo", response_model=TruckOut)
async def upload_photo(
    truck_id: str,
    file: UploadFile = File(...),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> TruckOut:
    content = await file.read()
    return fleet_svc.upload_truck_photo(db, storage, truck_id, file.filename or "photo", content, user)


@router.get("/{truck_id}/photo")
def get_photo(
    truck_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> Response:
    content, mime = fleet_svc.get_truck_photo(db, storage, truck_id, user)
    return Response(
        content=content,
        media_type=mime,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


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
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ActionMessage:
    if not body.ref:
        raise AppError("validation_error", "ref is required.", 422)
    ref = body.ref
    return check_and_store_idempotency(
        db,
        idempotency_key,
        f"POST /trucks/{truck_id}/assign {body.model_dump_json()}".encode(),
        lambda: fleet_svc.assign_truck(db, ref, truck_id, body.force, user, body.region_override, body.region_override_reason),
    )


@router.post("/{truck_id}/release", response_model=ActionMessage)
def release(
    truck_id: str,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ActionMessage:
    return check_and_store_idempotency(
        db,
        idempotency_key,
        f"POST /trucks/{truck_id}/release".encode(),
        lambda: fleet_svc.release_truck(db, truck_id, "", user),
    )


@router.put("/{truck_id}/driver", response_model=TruckOut)
def save_driver(
    truck_id: str,
    body: DriverOut,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> TruckOut:
    return fleet_svc.save_driver(db, truck_id, body.name, body.phone, body.license, user, body.user_id)


class DriverAccountCreate(BaseModel):
    email: EmailStr
    password: str | None = Field(default=None, min_length=8, max_length=128)


class DriverAccountOut(BaseModel):
    truck: TruckOut
    temporary_password: str


@router.post("/{truck_id}/driver/account", response_model=DriverAccountOut, status_code=201)
def provision_driver_account(
    truck_id: str,
    body: DriverAccountCreate,
    user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
) -> DriverAccountOut:
    truck, temp = fleet_svc.provision_driver_account(db, truck_id, body.email, user, body.password)
    return DriverAccountOut(truck=truck, temporary_password=temp)


@router.post("/{truck_id}/maintenance", response_model=TruckOut, status_code=201)
def add_maintenance(
    truck_id: str,
    body: MaintCreate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> TruckOut:
    return check_and_store_idempotency(
        db, idempotency_key, f"POST /trucks/{truck_id}/maintenance {body.model_dump_json()}".encode(),
        lambda: fleet_svc.add_maintenance(db, truck_id, body, user),
    )


@router.patch("/{truck_id}/maintenance/{maint_id}", response_model=TruckOut)
def set_maintenance_status(
    truck_id: str,
    maint_id: str,
    body: MaintUpdate,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> TruckOut:
    return fleet_svc.update_maintenance_status(db, truck_id, maint_id, body.status, user)
