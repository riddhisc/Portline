import json
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import ApiClient, OutboxEvent
from app.services.security_hmac import compute_signature

logger = logging.getLogger("portline.outbox")


def enqueue_outbox_event(
    db: Session,
    event_type: str,
    job_ref: str,
    data: dict[str, Any],
    source: str = "portline",
) -> OutboxEvent:
    event_id = uuid.uuid4()
    envelope = {
        "schema_version": "1",
        "event_id": str(event_id),
        "job_ref": job_ref,
        "event_type": event_type,
        "occurred_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "source": source,
        "data": data,
    }
    outbox = OutboxEvent(
        event_id=event_id,
        event_type=event_type,
        job_ref=job_ref,
        payload=envelope,
        status="pending",
        attempts=0,
        next_attempt_at=datetime.now(UTC),
        created_at=datetime.now(UTC),
    )
    db.add(outbox)
    db.flush()
    return outbox


def dispatch_outbox_events(db: Session, limit: int = 50) -> int:
    now = datetime.now(UTC)
    events = list(
        db.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.status == "pending", OutboxEvent.next_attempt_at <= now)
            .order_by(OutboxEvent.created_at.asc())
            .limit(limit)
        )
    )
    if not events:
        return 0

    clients = list(db.scalars(select(ApiClient).where(ApiClient.active.is_(True))))
    # Target clients with valid webhook_url
    webhook_clients = [c for c in clients if c.webhook_url]

    delivered_count = 0
    for ev in events:
        if not webhook_clients:
            # If no webhook subscriber configured yet, mark delivered to avoid infinite queueing
            ev.status = "delivered"
            ev.delivered_at = now
            delivered_count += 1
            continue

        success_all = True
        body_bytes = json.dumps(ev.payload, separators=(",", ":")).encode("utf-8")
        ts = int(time.time())

        for c in webhook_clients:
            sig = compute_signature(c.webhook_secret, ts, body_bytes)
            headers = {
                "Content-Type": "application/json",
                "X-Signature": f"t={ts},v1={sig}",
                "X-Api-Key": "outbound",
            }
            try:
                with httpx.Client(timeout=5.0) as client:
                    resp = client.post(c.webhook_url, content=body_bytes, headers=headers)
                    resp.raise_for_status()
            except Exception as exc:
                success_all = False
                ev.last_error = f"Error sending to {c.name}: {exc}"
                logger.warning("Failed outbox delivery for %s: %s", ev.event_id, exc)

        ev.attempts += 1
        if success_all:
            ev.status = "delivered"
            ev.delivered_at = datetime.now(UTC)
            delivered_count += 1
        else:
            if ev.attempts >= 5:
                ev.status = "dead_letter"
            else:
                backoff_seconds = (2 ** ev.attempts) * 2
                ev.next_attempt_at = datetime.now(UTC) + timedelta(seconds=backoff_seconds)

    db.commit()
    return delivered_count
