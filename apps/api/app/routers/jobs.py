from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.core import User
from app.schemas.integration import (
    AvailableTruckOut,
    ContractVersionOut,
    JobAssignTruckRequest,
    JobCancelRequest,
    JobCreate,
    JobLegOut,
    JobOut,
    PickupRequestCreate,
    PickupRequestOut,
    TrackingEventCreate,
    TrackingEventOut,
)
from app.services import jobs as job_svc
from app.services.cancellation import cancel_job
from app.services.security_hmac import require_api_scope

router = APIRouter(tags=["jobs-and-fleet"])


@router.get("/contract-version", response_model=ContractVersionOut)
def get_contract_version() -> ContractVersionOut:
    return ContractVersionOut()


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(
    response: Response,
    status: str | None = None,
    kind: str | None = None,
    customer: str | None = None,
    updated_since: datetime | None = None,
    limit: int = Query(50, ge=1, le=500),
    sort: str | None = Query(None, pattern="^updated_asc$", description="updated_asc enables keyset pagination"),
    cursor: str | None = Query(None, max_length=512),
    auth: Any = Depends(require_api_scope("jobs:read")),
    db: Session = Depends(get_db),
) -> list[JobOut]:
    next_cursor: list[str] = []
    items = job_svc.list_jobs(
        db,
        status=status,
        kind=kind,
        customer=customer,
        updated_since=updated_since,
        limit=limit,
        sort=sort,
        cursor=cursor,
        next_cursor_out=next_cursor,
    )
    if sort == "updated_asc":
        response.headers["X-Pagination"] = "keyset"  # lets clients tell a complete last page from a capped list
    if next_cursor:
        # Body stays a plain list (existing contract); the cursor travels in a header.
        response.headers["X-Next-Cursor"] = next_cursor[0]
    # Generate ETag from items
    if items:
        latest = max(i.updated_at for i in items)
        etag = f'"{len(items)}-{int(latest.timestamp())}"'
        response.headers["ETag"] = etag
    return items


@router.post("/jobs", response_model=JobOut, status_code=201)
async def create_job(
    request: Request,
    body: JobCreate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    auth: Any = Depends(require_api_scope("jobs:write")),
    db: Session = Depends(get_db),
) -> JobOut:
    raw_body = await request.body()
    actor = auth if isinstance(auth, User) else None
    return job_svc.check_and_store_idempotency(
        db, idempotency_key, raw_body, lambda: job_svc.create_job(db, body, actor)
    )


@router.get("/jobs/{job_ref}", response_model=JobOut)
def get_job(
    job_ref: str,
    auth: Any = Depends(require_api_scope("jobs:read")),
    db: Session = Depends(get_db),
) -> JobOut:
    return job_svc.get_job_by_ref(db, job_ref, auth if isinstance(auth, User) else None)


@router.get("/jobs/{job_ref}/legs", response_model=list[JobLegOut])
def get_job_legs(
    job_ref: str,
    auth: Any = Depends(require_api_scope("jobs:read")),
    db: Session = Depends(get_db),
) -> list[JobLegOut]:
    return job_svc.get_job_legs(db, job_ref, auth if isinstance(auth, User) else None)


@router.get("/jobs/{job_ref}/events", response_model=list[TrackingEventOut])
def get_job_events(
    job_ref: str,
    auth: Any = Depends(require_api_scope("jobs:read")),
    db: Session = Depends(get_db),
) -> list[TrackingEventOut]:
    return job_svc.get_job_events(db, job_ref, auth if isinstance(auth, User) else None)


@router.post("/jobs/{job_ref}/assign-truck", response_model=JobOut)
async def assign_truck(
    request: Request,
    job_ref: str,
    body: JobAssignTruckRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    auth: Any = Depends(require_api_scope("jobs:write")),
    db: Session = Depends(get_db),
) -> JobOut:
    raw_body = await request.body()
    actor = auth if isinstance(auth, User) else None
    return job_svc.check_and_store_idempotency(
        db, idempotency_key,
        raw_body,
        lambda: job_svc.assign_truck_to_job(
            db, job_ref, body.truck_id, body.force, actor, body.region_override, body.region_override_reason
        ),
    )


@router.post("/jobs/{job_ref}/cancel", response_model=JobOut)
async def cancel_job_endpoint(
    request: Request,
    job_ref: str,
    body: JobCancelRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    auth: Any = Depends(require_api_scope("jobs:write")),
    db: Session = Depends(get_db),
) -> JobOut:
    raw_body = await request.body()
    return job_svc.check_and_store_idempotency(
        db, idempotency_key, raw_body, lambda: cancel_job(db, job_ref, body.reason, auth)
    )


@router.post("/jobs/{job_ref}/events", response_model=TrackingEventOut, status_code=201)
async def post_job_event(
    request: Request,
    job_ref: str,
    body: TrackingEventCreate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    auth: Any = Depends(require_api_scope("events:write")),
    db: Session = Depends(get_db),
) -> TrackingEventOut:
    raw_body = await request.body()
    if idempotency_key and not body.idempotency_key:
        body.idempotency_key = idempotency_key
    actor = auth if isinstance(auth, User) else None
    return job_svc.check_and_store_idempotency(
        db, idempotency_key,
        raw_body,
        lambda: job_svc.record_tracking_event(db, job_ref, body, actor),
    )


@router.get("/trucks/available", response_model=list[AvailableTruckOut])
def get_available_trucks(
    region: str | None = None,
    truck_class: str | None = Query(None, alias="class"),
    _auth: Any = Depends(require_api_scope("jobs:read")),
    db: Session = Depends(get_db),
) -> list[AvailableTruckOut]:
    return job_svc.list_available_trucks(db, region=region, truck_class=truck_class)


@router.post("/pickup-requests", response_model=PickupRequestOut, status_code=201)
async def create_pickup_request(
    request: Request,
    body: PickupRequestCreate,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    auth: Any = Depends(require_api_scope("jobs:write")),
    db: Session = Depends(get_db),
) -> PickupRequestOut:
    raw_body = await request.body()
    actor = auth if isinstance(auth, User) else None
    return job_svc.check_and_store_idempotency(
        db, idempotency_key,
        raw_body,
        lambda: job_svc.create_pickup_request(db, body, actor),
    )
