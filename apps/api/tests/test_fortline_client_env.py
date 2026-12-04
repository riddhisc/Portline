"""Provision the fortline API client from environment variables (hosts without a shell)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.core import ApiClient
from app.seed import ensure_fortline_client_from_env
from app.services.security_hmac import hash_key

API_KEY = "a" * 40
INBOUND = "b" * 40
WEBHOOK = "c" * 40
WH_KEY = "d" * 40
URL = "https://fortline-api.example.com/api/integrations/portline/events"
NAMES = (
    "FORTLINE_CLIENT_API_KEY",
    "FORTLINE_CLIENT_INBOUND_SECRET",
    "FORTLINE_CLIENT_WEBHOOK_SECRET",
    "FORTLINE_WEBHOOK_API_KEY",
    "FORTLINE_WEBHOOK_URL",
)


def _set(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> None:  # type: ignore[misc]
    yield
    get_settings.cache_clear()


def _count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(ApiClient).where(ApiClient.name == "fortline")) or 0


def test_not_configured_does_nothing(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _set(monkeypatch)
    assert ensure_fortline_client_from_env(db) == "not configured"
    assert _count(db) == 0


def test_url_and_webhook_key_alone_do_not_trigger_provisioning(
    client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    _tc, db = client
    _set(monkeypatch, FORTLINE_WEBHOOK_URL=URL, FORTLINE_WEBHOOK_API_KEY=WH_KEY)
    assert ensure_fortline_client_from_env(db) == "not configured"


def test_creates_then_updates_one_client(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _set(
        monkeypatch,
        FORTLINE_CLIENT_API_KEY=API_KEY,
        FORTLINE_CLIENT_INBOUND_SECRET=INBOUND,
        FORTLINE_CLIENT_WEBHOOK_SECRET=WEBHOOK,
        FORTLINE_WEBHOOK_API_KEY=WH_KEY,
        FORTLINE_WEBHOOK_URL=URL,
    )
    assert ensure_fortline_client_from_env(db) == "created"
    c = db.scalar(select(ApiClient).where(ApiClient.name == "fortline"))
    assert c is not None
    assert c.api_key_hash == hash_key(API_KEY)
    assert c.inbound_secret == INBOUND
    assert c.webhook_secret == WEBHOOK
    assert c.webhook_api_key == WH_KEY
    assert c.webhook_url == URL
    assert c.active is True
    assert "jobs:write" in c.scopes

    # Restart with a rotated webhook key: same row, new value
    monkeypatch.setenv("FORTLINE_WEBHOOK_API_KEY", "e" * 40)
    get_settings.cache_clear()
    assert ensure_fortline_client_from_env(db) == "updated"
    assert _count(db) == 1
    db.refresh(c)
    assert c.webhook_api_key == "e" * 40


def test_partial_configuration_is_an_error(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _set(monkeypatch, FORTLINE_CLIENT_API_KEY=API_KEY)
    with pytest.raises(ValueError, match="missing"):
        ensure_fortline_client_from_env(db)
    assert _count(db) == 0


def test_short_secrets_are_rejected(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    _tc, db = client
    _set(
        monkeypatch,
        FORTLINE_CLIENT_API_KEY="short",
        FORTLINE_CLIENT_INBOUND_SECRET=INBOUND,
        FORTLINE_CLIENT_WEBHOOK_SECRET=WEBHOOK,
        FORTLINE_WEBHOOK_API_KEY=WH_KEY,
        FORTLINE_WEBHOOK_URL=URL,
    )
    with pytest.raises(ValueError, match="at least"):
        ensure_fortline_client_from_env(db)
