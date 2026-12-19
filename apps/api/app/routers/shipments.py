from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.ratelimit import limit_user
from app.db.session import get_db
from app.models.core import User
from app.schemas.core import (
    ActionMessage,
    AssignRequest,
    BulkImportRequest,
    BulkImportResponse,
    NoteCreateRequest,
    ShipmentCreate,
    ShipmentListResponse,
    ShipmentOut,
    ShipmentUpdate,
    StatusUpdateRequest,
)
from app.schemas.integration import JobCancelRequest
from app.services import fleet as fleet_svc
from app.services import shipments as ship_svc
from app.services.auth import get_current_user, require_role
from app.services.cancellation import cancel_job
from app.services.jobs import check_and_store_idempotency

router = APIRouter(prefix="/shipments", tags=["shipments"])


@router.get("", response_model=ShipmentListResponse)
def list_shipments(
    q: str = "",
    type: str = "All",
    status: str = "All",
    region: str = "All",
    needsAttention: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShipmentListResponse:
    return ship_svc.list_shipments(
        db,
        q=q,
        shipment_type=type,
        status=status,
        region=region,
        needs_attn=needsAttention,
        page=page,
        page_size=page_size,
        actor=user,
    )


@router.post("", response_model=ShipmentOut, status_code=201)
def create_shipment(
    body: ShipmentCreate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ShipmentOut:
    return check_and_store_idempotency(
        db, idempotency_key, f"POST /shipments {body.model_dump_json()}".encode(), lambda: ship_svc.create_shipment(db, body, user)
    )


@router.post(
    "/bulk",
    response_model=BulkImportResponse,
    status_code=201,
    dependencies=[Depends(limit_user("upload"))],
)
def bulk_import(
    body: BulkImportRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> BulkImportResponse:
    return check_and_store_idempotency(
        db, idempotency_key, f"POST /shipments/bulk {body.model_dump_json()}".encode(),
        lambda: ship_svc.bulk_create_shipments(db, body.shipments, user),
    )


@router.get("/{ref}", response_model=ShipmentOut)
def get_shipment(
    ref: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShipmentOut:
    return ship_svc.get_shipment(db, ref, user)


@router.patch("/{ref}", response_model=ShipmentOut)
def update_shipment(
    ref: str,
    body: ShipmentUpdate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ShipmentOut:
    return check_and_store_idempotency(
        db, idempotency_key, f"PATCH /shipments/{ref} {body.model_dump_json()}".encode(),
        lambda: ship_svc.update_shipment(db, ref, body, user),
    )


@router.delete("/{ref}", status_code=204)
def delete_shipment(
    ref: str,
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> None:
    ship_svc.delete_shipment(db, ref, user)


@router.post("/{ref}/status", response_model=ShipmentOut)
def update_status(
    ref: str,
    body: StatusUpdateRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ShipmentOut:
    return check_and_store_idempotency(
        db,
        idempotency_key,
        f"POST /shipments/{ref}/status {body.model_dump_json()}".encode(),
        lambda: ship_svc.update_shipment_status(db, ref, body.status, body.note, user),
    )


@router.post("/{ref}/cancel", response_model=ShipmentOut)
def cancel_shipment(
    ref: str,
    body: JobCancelRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ShipmentOut:
    def run() -> ShipmentOut:
        cancel_job(db, ref, body.reason, user)
        return ship_svc.get_shipment(db, ref, user)

    return check_and_store_idempotency(
        db, idempotency_key, f"POST /shipments/{ref}/cancel {body.model_dump_json()}".encode(), run
    )


@router.post("/{ref}/notes", response_model=ShipmentOut)
def add_note(
    ref: str,
    body: NoteCreateRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ShipmentOut:
    return check_and_store_idempotency(
        db, idempotency_key, f"POST /shipments/{ref}/notes {body.model_dump_json()}".encode(),
        lambda: ship_svc.add_shipment_note(db, ref, body.txt, user),
    )


@router.post("/{ref}/assign", response_model=ActionMessage)
def assign_truck(
    ref: str,
    body: AssignRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ActionMessage:
    if not body.truck_id:
        raise AppError("validation_error", "truck_id is required.", 422)
    truck_id = body.truck_id
    return check_and_store_idempotency(
        db,
        idempotency_key,
        f"POST /shipments/{ref}/assign {body.model_dump_json()}".encode(),
        lambda: fleet_svc.assign_truck(db, ref, truck_id, body.force, user, body.region_override, body.region_override_reason),
    )


@router.post("/{ref}/release", response_model=ActionMessage)
def release_truck(
    ref: str,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
) -> ActionMessage:
    return check_and_store_idempotency(
        db,
        idempotency_key,
        f"POST /shipments/{ref}/release".encode(),
        lambda: fleet_svc.release_shipment_truck(db, ref, "released from shipment panel", user),
    )
