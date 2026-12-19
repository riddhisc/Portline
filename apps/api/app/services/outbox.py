import json
import logging
import random
import re
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import and_, or_, select, text
from sqlalchemy.orm import Session, aliased

from app.core.config import get_settings
from app.models.core import ApiClient, OutboxEvent
from app.services.security_hmac import compute_signature, compute_signature_v2, url_target

logger = logging.getLogger("portline.outbox")

# Event types Maritera has a published schema for (contracts/schemas/events). Anything else is recorded
# as "not_synced" so it is visible in the outbox manager and never reported as delivered.
SUPPORTED_EVENT_TYPES = frozenset({
    "job.created", "truck.assigned", "truck.departed_pickup", "container.gated_in_port", "road_leg.delayed",
    "truck.arrived_consignee", "delivery.completed", "pod.uploaded", "truck.compliance_issue",
})
EXTENDED_EVENT_TYPES = frozenset({"truck.arrived_pickup", "pickup.completed", "truck.in_transit"})
JOB_REF_RE = re.compile(r"^JOB-\d{4}-\d{6}$")

# A missing key is a configuration problem, not a transient network failure: the event stays
# pending (never dead-lettered, never silently "delivered") and is retried after this delay.
CONFIG_RETRY_SECONDS = 60


# Required `data` fields per Maritera schema (mirrors contracts/schemas/events; a test keeps them identical).
REQUIRED_DATA_FIELDS: dict[str, tuple[str, ...]] = {
    "job.created": ("job_ref", "customer_name", "type", "origin", "destination", "port"),
    "truck.assigned": ("job_ref", "truck_id", "truck_name", "truck_class"),
    "truck.departed_pickup": ("container_no", "location"),
    "container.gated_in_port": ("container_no", "port_node"),
    "road_leg.delayed": ("reason",),
    "truck.arrived_consignee": ("consignee_address",),
    "delivery.completed": ("delivered_at", "received_by"),
    "pod.uploaded": ("document_id", "filename"),
    "truck.compliance_issue": ("issue_type", "severity", "description"),
}


def missing_required(event_type: str, data: dict[str, Any]) -> list[str]:
    return [f for f in REQUIRED_DATA_FIELDS.get(event_type, ()) if data.get(f) in (None, "")]


def not_synced_reason(event_type: str, job_ref: str, data: dict[str, Any] | None = None) -> str | None:
    """Why an event must not be sent to Maritera right now, or None if it can be."""
    st = get_settings()
    if event_type in SUPPORTED_EVENT_TYPES:
        pass
    elif event_type in EXTENDED_EVENT_TYPES and st.maritera_extended_events_enabled:
        pass
    elif event_type == "job.cancelled" and st.maritera_cancel_event_enabled:
        pass
    else:
        return (
            f"Not sent: Maritera has no published schema for '{event_type}'. "
            "Recorded locally only; enable the matching flag once Maritera supports it."
        )
    if not JOB_REF_RE.match(job_ref or ""):
        return f"Not sent: job_ref '{job_ref}' does not match JOB-YYYY-NNNNNN, which Maritera requires."
    if data is not None:
        missing = missing_required(event_type, data)
        if missing:
            return (
                f"Not sent: '{event_type}' is missing fields Maritera requires: {', '.join(missing)}. "
                "Recorded locally only (nothing was invented to fill them)."
            )
    return None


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
    blocked = not_synced_reason(event_type, job_ref, data)
    outbox = OutboxEvent(
        event_id=event_id,
        event_type=event_type,
        job_ref=job_ref,
        payload=envelope,
        status="not_synced" if blocked else "pending",
        attempts=0,
        next_attempt_at=datetime.now(UTC),
        last_error=blocked,
        created_at=datetime.now(UTC),
    )
    db.add(outbox)
    db.flush()
    return outbox


def ensure_job_created(db: Session, sh: Any) -> OutboxEvent | None:
    """Emit job.created for a shipment exactly once, whichever path created the job (API, UI, bulk import).

    Returns the new event, or None when the job already has one (any status). Callers run this in the same
    transaction as the job itself, and before emitting later events, so job.created is always first.
    """
    job_ref = sh.job_ref
    if not job_ref:
        return None
    exists = db.scalar(
        select(OutboxEvent.id).where(OutboxEvent.job_ref == job_ref, OutboxEvent.event_type == "job.created").limit(1)
    )
    if exists is not None:
        return None
    return enqueue_outbox_event(
        db, "job.created", job_ref,
        {
            "job_ref": job_ref,
            "customer_name": sh.cust,
            "type": sh.type,
            "origin": sh.origin,
            "destination": sh.dest,
            "port": sh.port,
            "container_no": sh.container_no or "",
            "cargo": sh.cargo,
            "eta": sh.eta,
        },
    )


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


def dispatch_outbox_events(db: Session, limit: int = 50, _again: bool = True) -> int:
    """Deliver due outbox events to every active client that has a webhook URL.

    Guarantees: at-least-once delivery (receivers dedupe by event_id); an event is only marked
    delivered after a 2xx from every subscriber; with no subscriber, or a subscriber without a
    configured webhook_api_key, the event stays pending instead of being dropped.
    Returns the number of events delivered in this call.
    """
    settings = get_settings()
    now = datetime.now(UTC)
    # Per-job ordering: an event is held back while an earlier event of the same job is waiting for its retry,
    # so a failed delivery is not overtaken by later events of that job.
    earlier = aliased(OutboxEvent)
    blocker = (
        select(earlier.id)
        .where(
            earlier.job_ref == OutboxEvent.job_ref,
            earlier.status == "pending",
            earlier.next_attempt_at > now,  # waiting for a retry; due ones go first within this batch
            or_(earlier.created_at < OutboxEvent.created_at,
                and_(earlier.created_at == OutboxEvent.created_at, earlier.id < OutboxEvent.id)),
        )
        .exists()
    )
    # Creation first: while a job's job.created exists and is not delivered (not_synced, pending, dead_letter),
    # none of that job's other events are sent. Jobs without a job.created row (legacy) are not held.
    creation = aliased(OutboxEvent)
    creation_open = (
        select(creation.id)
        .where(creation.job_ref == OutboxEvent.job_ref, creation.event_type == "job.created",
               creation.status != "delivered")
        .exists()
    )
    events = list(
        db.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.status == "pending", OutboxEvent.next_attempt_at <= now, ~blocker,
                   or_(OutboxEvent.event_type == "job.created", ~creation_open))
            .order_by(OutboxEvent.created_at.asc(), OutboxEvent.id.asc())
            .limit(limit)
            # Two workers never take the same row (PostgreSQL); receivers also dedupe by event_id.
            .with_for_update(skip_locked=True)
        )
    )
    if not events:
        return 0

    clients = list(db.scalars(select(ApiClient).where(ApiClient.active.is_(True))))
    webhook_clients = [c for c in clients if c.webhook_url]

    delivered_count = 0
    creation_delivered = False
    receiver_down = False
    held_jobs: set[str] = set()  # jobs whose earlier event was not delivered in this tick: later ones wait
    bind = db.get_bind()
    use_advisory = bind.dialect.name == "postgresql"
    for ev in events:
        if receiver_down:
            break  # remaining events stay pending; do not wait out a timeout per event while the receiver is down
        if ev.job_ref in held_jobs:
            continue
        if not _claim_job(db, ev, use_advisory):
            held_jobs.add(ev.job_ref)
            continue
        if not webhook_clients:
            # Nobody to deliver to yet: keep the event, do not pretend it was delivered.
            ev.last_error = "No active API client with a webhook_url is configured."
            ev.next_attempt_at = now + timedelta(seconds=CONFIG_RETRY_SECONDS)
            held_jobs.add(ev.job_ref)
            continue

        body_bytes = json.dumps(ev.payload, separators=(",", ":")).encode("utf-8")
        ts = int(time.time())
        success_all = True
        transient_failure = False
        auth_failure = False
        rate_limit_wait: float | None = None
        permanent: list[str] = []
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
            except httpx.HTTPStatusError as exc:
                success_all = False
                code = exc.response.status_code
                excerpt = (exc.response.text or "")[:200].replace("\n", " ")
                errors.append(f"{c.name} answered HTTP {code}: {excerpt}".strip())
                logger.warning("Outbox delivery for %s got HTTP %s", ev.event_id, code)
                if code == 429:
                    wait = parse_retry_after(exc.response.headers.get("Retry-After"))
                    rate_limit_wait = max(rate_limit_wait or 0.0, wait)
                elif code in (401, 403):
                    auth_failure = True
                elif 400 <= code < 500 and code != 408:
                    permanent.append(f"{c.name}: HTTP {code} {excerpt}".strip())
                else:  # 408, 5xx: the receiver may recover
                    transient_failure = True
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
            if ev.event_type == "job.created":
                creation_delivered = True
            continue

        ev.last_error = " | ".join(errors)
        held_jobs.add(ev.job_ref)
        if transient_failure:
            receiver_down = True
            ev.attempts += 1
            if ev.attempts >= settings.outbox_max_attempts:
                ev.status = "dead_letter"
            else:
                ev.next_attempt_at = datetime.now(UTC) + timedelta(seconds=backoff_seconds(ev.attempts))
        elif rate_limit_wait is not None:
            # Rate limited: honour Retry-After, do not count it as a failure, and stop hammering the receiver
            # for the rest of this tick. Other events stay pending untouched.
            ev.next_attempt_at = datetime.now(UTC) + timedelta(seconds=rate_limit_wait)
            receiver_down = True
        elif auth_failure:
            # Bad credentials affect every event, not this one: keep it pending, do not burn attempts.
            ev.next_attempt_at = now + timedelta(seconds=CONFIG_RETRY_SECONDS)
            receiver_down = True
        elif permanent:
            # The receiver rejected this event itself. Park it (dead_letter, replayable) and carry on: other
            # events, including other jobs, are unaffected.
            ev.attempts += 1
            ev.status = "dead_letter"
            ev.last_error = "Rejected by Maritera (permanent): " + " | ".join(permanent)
        else:
            # Pure configuration problem: do not burn attempts or dead-letter.
            ev.next_attempt_at = now + timedelta(seconds=CONFIG_RETRY_SECONDS)

    db.commit()
    if creation_delivered and _again and not receiver_down:
        # job.created just went out: release that job's waiting events now, in order, in a second pass.
        delivered_count += dispatch_outbox_events(db, limit, _again=False)
    return delivered_count


RETRY_AFTER_DEFAULT = 30.0
RETRY_AFTER_MAX = 3600.0


def parse_retry_after(value: str | None) -> float:
    """Retry-After as seconds or an HTTP date, clamped to 1..3600s; a missing/invalid header gets a default."""
    if not value:
        return RETRY_AFTER_DEFAULT
    value = value.strip()
    try:
        secs = float(value)
    except ValueError:
        try:
            from email.utils import parsedate_to_datetime

            when = parsedate_to_datetime(value)
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            secs = (when - datetime.now(UTC)).total_seconds()
        except (TypeError, ValueError):
            return RETRY_AFTER_DEFAULT
    return min(max(secs, 1.0), RETRY_AFTER_MAX)


def _claim_job(db: Session, ev: OutboxEvent, use_advisory: bool) -> bool:
    """Take the right to deliver this job's next event, or say no.

    PostgreSQL: a per-job transaction advisory lock is held until this worker commits, so two workers never
    send events of the same job at once. After winning the lock, the event is only sent when no earlier event
    of the job is still pending (for instance one another worker holds in flight, or one that is not due yet).
    The lock is released with the connection, so a crashed worker never blocks a job: its event stays pending
    and is re-sent with the same event_id.
    """
    db.flush()  # sessions run with autoflush off: make this tick's earlier status changes visible
    if ev.event_type != "job.created":
        open_creation = db.scalar(
            select(OutboxEvent.id).where(
                OutboxEvent.job_ref == ev.job_ref, OutboxEvent.event_type == "job.created",
                OutboxEvent.status != "delivered",
            ).limit(1)
        )
        if open_creation is not None:
            return False
    if use_advisory:
        got = db.execute(
            text("SELECT pg_try_advisory_xact_lock(hashtext(:k))"), {"k": f"portline.outbox:{ev.job_ref}"}
        ).scalar()
        if not got:
            return False
    earlier = aliased(OutboxEvent)
    pending_before = db.scalar(
        select(earlier.id)
        .where(
            earlier.job_ref == ev.job_ref,
            earlier.status == "pending",
            earlier.id != ev.id,
            or_(earlier.created_at < ev.created_at,
                and_(earlier.created_at == ev.created_at, earlier.id < ev.id)),
        )
        .limit(1)
    )
    return pending_before is None
