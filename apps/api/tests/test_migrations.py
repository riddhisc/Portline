"""Alembic migrations on a real PostgreSQL database (skipped unless TEST_DATABASE_URL is PostgreSQL)."""

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text

from alembic import command
from alembic.config import Config
from app.core.config import get_settings

PG_URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(
    not PG_URL.startswith("postgresql"), reason="migration test needs PostgreSQL (TEST_DATABASE_URL)"
)

API_ROOT = Path(__file__).resolve().parents[1]


def _reset(url: str) -> None:
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()


def _config() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "alembic"))
    return cfg


def test_upgrade_downgrade_upgrade_on_postgres(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", PG_URL)
    get_settings.cache_clear()
    _reset(PG_URL)
    cfg = _config()
    try:
        command.upgrade(cfg, "head")
        engine = create_engine(PG_URL)
        insp = inspect(engine)
        assert "api_clients" in insp.get_table_names()
        assert "webhook_api_key" in {c["name"] for c in insp.get_columns("api_clients")}
        with engine.connect() as conn:
            assert conn.execute(text("SELECT nextval('job_ref_seq')")).scalar() is not None

        # Downgrade one revision from the current head (0007 -> 0006), then upgrade again.
        command.downgrade(cfg, "-1")
        inspector = inspect(create_engine(PG_URL))
        assert "vehicle_registration" not in {c["name"] for c in inspector.get_columns("trucks")}
        assert "gstin" not in {c["name"] for c in inspector.get_columns("shipments")}
        assert "eway_bill_no" not in {c["name"] for c in inspector.get_columns("shipments")}
        assert "command_idempotency" not in inspector.get_table_names()
        # Earlier migrations remain applied when only the latest revision is downgraded.
        assert "webhook_api_key" in {c["name"] for c in inspector.get_columns("api_clients")}
        command.upgrade(cfg, "head")
        inspector = inspect(create_engine(PG_URL))
        assert "vehicle_registration" in {c["name"] for c in inspector.get_columns("trucks")}
        assert "gstin" in {c["name"] for c in inspector.get_columns("shipments")}
        assert "eway_bill_no" in {c["name"] for c in inspector.get_columns("shipments")}
        assert "command_idempotency" in inspector.get_table_names()
        assert "webhook_api_key" in {c["name"] for c in inspector.get_columns("api_clients")}
        engine.dispose()
    finally:
        _reset(PG_URL)
        get_settings.cache_clear()
