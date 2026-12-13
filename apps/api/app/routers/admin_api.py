import uuid
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.ratelimit import limit_user
from app.db.session import get_db
from app.models.core import ApiClient, OutboxEvent, User
from app.schemas.integration import (
    ApiClientCreate,
    ApiClientCreatedResponse,
    ApiClientOut,
    OutboxEventOut,
)
from app.services import auth as auth_svc
from app.services.outbox import dispatch_outbox_events
from app.services.security_hmac import generate_credentials, hash_key

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/clients", response_model=ApiClientCreatedResponse, status_code=201, dependencies=[Depends(limit_user("admin_action"))])
def create_api_client(
    body: ApiClientCreate,
    _admin: User = Depends(auth_svc.require_role("admin")),
    db: Session = Depends(get_db),
) -> ApiClientCreatedResponse:
    existing = db.scalar(select(ApiClient).where(ApiClient.name == body.name.strip()))
    if existing:
        raise AppError("duplicate_name", f"API client '{body.name}' already exists.", 409)

    api_key, inbound_sec, wh_sec = generate_credentials()
    client = ApiClient(
        name=body.name.strip(),
        api_key_hash=hash_key(api_key),
        inbound_secret=inbound_sec,
        webhook_url=body.webhook_url.strip(),
        webhook_secret=wh_sec,
        scopes=body.scopes,
        active=True,
    )
    db.add(client)
    db.commit()

    return ApiClientCreatedResponse(
        name=client.name,
        api_key=api_key,
        inbound_secret=inbound_sec,
        webhook_secret=wh_sec,
        scopes=client.scopes,
    )


@router.post("/clients/{client_id}/rotate", response_model=ApiClientCreatedResponse, dependencies=[Depends(limit_user("admin_action"))])
def rotate_api_client(
    client_id: uuid.UUID,
    _admin: User = Depends(auth_svc.require_role("admin")),
    db: Session = Depends(get_db),
) -> ApiClientCreatedResponse:
    client = db.scalar(select(ApiClient).where(ApiClient.id == client_id))
    if not client:
        raise AppError("not_found", "API client not found.", 404)

    api_key, inbound_sec, wh_sec = generate_credentials()
    client.api_key_hash = hash_key(api_key)
    client.inbound_secret = inbound_sec
    client.webhook_secret = wh_sec
    db.commit()

    return ApiClientCreatedResponse(
        name=client.name,
        api_key=api_key,
        inbound_secret=inbound_sec,
        webhook_secret=wh_sec,
        scopes=client.scopes,
    )


@router.get("/clients", response_model=list[ApiClientOut])
def list_api_clients(
    _admin: User = Depends(auth_svc.require_role("admin")),
    db: Session = Depends(get_db),
) -> list[ApiClientOut]:
    return list(db.scalars(select(ApiClient).order_by(ApiClient.created_at.desc())))


@router.get("/outbox", response_model=list[OutboxEventOut])
def list_outbox_events(
    status: str | None = None,
    _admin: User = Depends(auth_svc.require_role("admin")),
    db: Session = Depends(get_db),
) -> list[OutboxEventOut]:
    stmt = select(OutboxEvent).order_by(OutboxEvent.created_at.desc()).limit(100)
    if status:
        stmt = stmt.where(OutboxEvent.status == status)
    return list(db.scalars(stmt))


@router.post("/outbox/{event_id}/replay", dependencies=[Depends(limit_user("admin_action"))])
def replay_outbox_event(
    event_id: uuid.UUID,
    _admin: User = Depends(auth_svc.require_role("admin")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    ev = db.scalar(select(OutboxEvent).where(OutboxEvent.event_id == event_id))
    if not ev:
        raise AppError("not_found", "Outbox event not found.", 404)
    ev.status = "pending"
    ev.attempts = 0
    ev.last_error = None
    db.commit()
    dispatch_outbox_events(db)
    return {"status": "replayed", "event_id": str(event_id)}


@router.post("/outbox/dispatch", dependencies=[Depends(limit_user("admin_action"))])
def trigger_dispatch(
    _admin: User = Depends(auth_svc.require_role("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    count = dispatch_outbox_events(db)
    return {"dispatched": count}
