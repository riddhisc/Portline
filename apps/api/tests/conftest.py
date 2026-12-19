import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, Session], None, None]:
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        db_file = tmp_path / "test_portline.db"
        test_db_url = f"sqlite:///{db_file}"

    storage_dir = tmp_path / "docs"
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    monkeypatch.setenv("STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("JWT_SECRET", "test-secret-key-at-least-32-characters-long")
    # Fleet compatibility rules are ON by default in production; most tests are about other things.
    # tests/test_fleet_rules.py switches them on explicitly.
    for rule in ("TRUCK_TYPE", "REGION", "CAPACITY"):
        monkeypatch.setenv(f"FLEET_ENFORCE_{rule}", "false")
    # Malware scanning is required in production; tests opt in with a fake scanner.
    monkeypatch.setenv("MALWARE_SCAN_MODE", "disabled")
    get_settings.cache_clear()

    connect_args = {"check_same_thread": False} if test_db_url.startswith("sqlite") else {}
    engine = create_engine(test_db_url, connect_args=connect_args)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "postgresql":
        # Created by Alembic migration 0002 in real deployments; create_all does not know about it.
        with engine.begin() as conn:
            conn.execute(text("CREATE SEQUENCE IF NOT EXISTS job_ref_seq START WITH 1 INCREMENT BY 1"))
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    db = TestingSession()
    seed_database(db)

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as tc:
        yield tc, db

    db.close()
    engine.dispose()
    get_settings.cache_clear()
