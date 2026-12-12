import json
import logging
import random
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.core import ApiClient, OutboxEvent
from app.services.security_hmac import compute_signature, compute_signature_v2, url_target

logger = logging.getLogger("portline.outbox")

# A missing key is a configuration problem, not a transient network failure: the event stays
# pending (never dead-lettered, never silently "delivered") and is retried after this delay.
CONFIG_RETRY_SECONDS = 60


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


def _post(url: str, body: bytes, headers: dict[str, str]) -> httpx.Response:
    """Single HTTP call, isolated so tests can replace it."""
    # A sleeping Render service holds the request while it boots (~60s). A short timeout would fail every
    # first delivery and burn retry attempts, so allow a cold start to finish.
    with httpx.Client(timeout=httpx.Timeout(75.0, connect=15.0)) as client:
        resp = client.post(url, content=body, headers=headers)
        resp.raise_for_status()
        return resp


def backoff_seconds(attempts: int) -> float:
    """Exponential backoff with +/-20% jitter: ~4s, 8s, 16s, 32s ..."""
    base = float((2**attempts) * 2)
    return base * random.uniform(0.8, 1.2)


def dispatch_outbox_events(db: Session, limit: int = 50) -> int:
    """Deliver due outbox events to every active client that has a webhook URL.

    Guarantees: at-least-once delivery (receivers dedupe by event_id); an event is only marked
    delivered after a 2xx from every subscriber; with no subscriber, or a subscriber without a
    configured webhook_api_key, the event stays pending instead of being dropped.
    Returns the number of events delivered in this call.
    """
    settings = get_settings()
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
    webhook_clients = [c for c in clients if c.webhook_url]

    delivered_count = 0
    receiver_down = False
    for ev in events:
        if receiver_down:
            break  # remaining events stay pending; do not wait out a timeout per event while the receiver is down
        if not webhook_clients:
            # Nobody to deliver to yet: keep the event, do not pretend it was delivered.
            ev.last_error = "No active API client with a webhook_url is configured."
            ev.next_attempt_at = now + timedelta(seconds=CONFIG_RETRY_SECONDS)
            continue

        body_bytes = json.dumps(ev.payload, separators=(",", ":")).encode("utf-8")
        ts = int(time.time())
        success_all = True
        transient_failure = False
        errors: list[str] = []

        for c in webhook_clients:
            if not c.webhook_api_key:
                success_all = False
                errors.append(
                    f"Client '{c.name}' has no webhook_api_key configured; delivery refused."
                )
                continue
            sig = compute_signature(c.webhook_secret, ts, body_bytes)
            sig2 = compute_signature_v2(c.webhook_secret, ts, "POST", url_target(c.webhook_url), body_bytes)
            headers = {
                "Content-Type": "application/json",
                "X-Api-Key": c.webhook_api_key,
                "X-Signature": f"t={ts},v1={sig},v2={sig2}",
                "Idempotency-Key": str(ev.event_id),
                "X-Request-ID": f"outbox-{ev.event_id}",
            }
            try:
                _post(c.webhook_url, body_bytes, headers)
            except Exception as exc:
                success_all = False
                transient_failure = True
                errors.append(f"Error sending to {c.name}: {exc}")
                logger.warning("Failed outbox delivery for %s: %s", ev.event_id, exc)

        if success_all:
            ev.attempts += 1
            ev.status = "delivered"
            ev.delivered_at = datetime.now(UTC)
            ev.last_error = None
            delivered_count += 1
            continue

        ev.last_error = " | ".join(errors)
        if not transient_failure:
            # Pure configuration problem: do not burn attempts or dead-letter.
            ev.next_attempt_at = now + timedelta(seconds=CONFIG_RETRY_SECONDS)
            continue

        receiver_down = True
        ev.attempts += 1
        if ev.attempts >= settings.outbox_max_attempts:
            ev.status = "dead_letter"
        else:
            ev.next_attempt_at = datetime.now(UTC) + timedelta(seconds=backoff_seconds(ev.attempts))

    db.commit()
    return delivered_count
