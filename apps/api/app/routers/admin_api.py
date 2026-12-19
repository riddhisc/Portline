import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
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
from app.services.audit import log_audit
from app.services.outbox import dispatch_outbox_events, missing_required, not_synced_reason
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


class OutboxReplayBody(BaseModel):
    """Optional genuine values for required fields that were missing when the event was recorded."""

    supply: dict[str, str] = Field(default_factory=dict)


@router.post("/outbox/{event_id}/replay", dependencies=[Depends(limit_user("admin_action"))])
def replay_outbox_event(
    event_id: uuid.UUID,
    body: OutboxReplayBody | None = None,
    _admin: User = Depends(auth_svc.require_role("admin")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    ev = db.scalar(select(OutboxEvent).where(OutboxEvent.event_id == event_id))
    if not ev:
        raise AppError("not_found", "Outbox event not found.", 404)
    audit_after: dict[str, Any] = {"event_type": ev.event_type, "previous_status": ev.status}
    if body and body.supply and ev.status != "not_synced":
        raise AppError("supply_not_applicable", "Values can only be supplied for a not_synced event.", 409)
    if ev.status == "not_synced":
        raw = body.supply if body else {}
        supply: dict[str, str] = {}
        for k, v in raw.items():
            val = (v or "").strip()
            if not val:
                raise AppError("invalid_supply", f"'{k}' is blank; supply the real value.", 422)
            if len(val) > 255 or any(ord(ch) < 32 for ch in val):
                raise AppError("invalid_supply", f"'{k}' must be one line of at most 255 characters.", 422)
            supply[k] = val
        data_now = dict(ev.payload.get("data") or {})
        merged = data_now
        if supply:
            allowed = set(missing_required(ev.event_type, data_now))
            bad = sorted(set(supply) - allowed)
            if bad:
                raise AppError(
                    "invalid_supply",
                    f"Only fields that were missing can be supplied ({', '.join(sorted(allowed)) or 'none'}); "
                    f"not: {', '.join(bad)}.",
                    422,
                )
            merged = {**data_now, **supply}
        # Checked before anything is stored: a replay that still cannot be sent changes nothing.
        reason = not_synced_reason(ev.event_type, ev.job_ref, merged)
        if reason:
            raise AppError("not_replayable", reason, 409)
        if supply:
            # Same event, same event_id: missing values are filled in (never overwritten); the original reason
            # and data stay in the audit trail.
            audit_after["original_reason"] = ev.last_error
            audit_after["original_data"] = data_now
            audit_after["supplied_fields"] = sorted(supply)
            ev.payload = {**ev.payload, "data": merged}
    ev.status = "pending"
    ev.attempts = 0
    ev.last_error = None
    ev.next_attempt_at = datetime.now(UTC)
    log_audit(db, _admin, "outbox.replay", "outbox_event", str(event_id), None, audit_after)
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
