import collections
import hashlib
import hmac
import secrets
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import decode_token
from app.db.session import get_db
from app.models.core import ApiClient, User

# In-memory sliding window rate limiter: key_digest -> list of timestamps
_RATE_LIMIT_STORE: dict[str, collections.deque[float]] = {}
RATE_LIMIT_MAX_REQUESTS = 120
RATE_LIMIT_WINDOW_SECONDS = 60


def check_rate_limit(key_digest: str) -> None:
    now = time.time()
    q = _RATE_LIMIT_STORE.setdefault(key_digest, collections.deque())
    while q and q[0] <= now - RATE_LIMIT_WINDOW_SECONDS:
        q.popleft()
    if len(q) >= RATE_LIMIT_MAX_REQUESTS:
        raise AppError("rate_limit_exceeded", "API rate limit exceeded. Try again later.", 429)
    q.append(now)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def generate_credentials() -> tuple[str, str, str]:
    api_key = f"pl_key_{secrets.token_urlsafe(32)}"
    inbound_secret = f"pl_sec_{secrets.token_hex(24)}"
    webhook_secret = f"pl_whsec_{secrets.token_hex(24)}"
    return api_key, inbound_secret, webhook_secret


def generate_webhook_api_key() -> str:
    return f"pl_whk_{secrets.token_urlsafe(32)}"


def compute_signature(secret: str, timestamp: int, payload: bytes) -> str:
    msg = f"{timestamp}.".encode() + payload
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_hmac_signature(
    secret: str,
    signature_header: str | None,
    raw_body: bytes,
    max_age_seconds: int = 300,
) -> None:
    if not signature_header:
        raise AppError("missing_signature", "X-Signature header required.", 401)

    parts: dict[str, str] = {}
    for item in signature_header.split(","):
        if "=" in item:
            k, v = item.strip().split("=", 1)
            parts[k] = v

    if "t" not in parts or "v1" not in parts:
        raise AppError("invalid_signature_format", "X-Signature must contain t=<unix>,v1=<hex>.", 401)

    try:
        t = int(parts["t"])
    except ValueError as exc:
        raise AppError("invalid_timestamp", "Signature timestamp must be an integer.", 401) from exc

    now = int(time.time())
    if abs(now - t) > max_age_seconds:
        raise AppError("signature_expired", "Signature timestamp is outside the allowed tolerance.", 401)

    expected = compute_signature(secret, t, raw_body)
    if not hmac.compare_digest(expected, parts["v1"]):
        raise AppError("signature_mismatch", "HMAC signature verification failed.", 401)


async def authenticate_api_client(
    request: Request,
    x_api_key: str | None = Header(None, alias="X-Api-Key"),
    x_signature: str | None = Header(None, alias="X-Signature"),
    db: Session = Depends(get_db),
) -> ApiClient:
    if not x_api_key:
        raise AppError("missing_api_key", "X-Api-Key header required.", 401)

    key_digest = hash_key(x_api_key.strip())
    check_rate_limit(key_digest)

    client = db.scalar(
        select(ApiClient).where(ApiClient.api_key_hash == key_digest, ApiClient.active.is_(True))
    )
    if not client:
        raise AppError("unauthorized", "Invalid or inactive API key.", 401)

    body = await request.body()
    # Always enforce HMAC verification when signature header provided or on non-GET
    if x_signature or request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        verify_hmac_signature(client.inbound_secret, x_signature, body)

    client.last_used_at = datetime.now(UTC)
    db.commit()
    return client


def require_api_scope(required_scope: str) -> Callable[..., Any]:
    async def _dependency(
        request: Request,
        db: Session = Depends(get_db),
    ) -> ApiClient | User:
        # Check if caller is using user JWT auth
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
            try:
                payload = decode_token(token)
                if payload.get("type") == "access":
                    user = db.get(User, uuid.UUID(str(payload["sub"])))
                    if user and user.active:
                        return user
            except Exception:
                pass

        # Otherwise system API key auth
        client = await authenticate_api_client(
            request,
            x_api_key=request.headers.get("X-Api-Key"),
            x_signature=request.headers.get("X-Signature"),
            db=db,
        )
        if required_scope not in (client.scopes or []):
            raise AppError("forbidden_scope", f"API client lacks required scope: {required_scope}", 403)
        return client

    return _dependency
