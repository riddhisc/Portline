import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings


def _enable(monkeypatch: pytest.MonkeyPatch, email: str | None = None) -> None:
    monkeypatch.setenv("DEMO_LOGIN_ENABLED", "true")
    if email:
        monkeypatch.setenv("DEMO_LOGIN_EMAIL", email)
    get_settings.cache_clear()


def test_options_reports_disabled_by_default(client: tuple[TestClient, Session]) -> None:
    tc, _ = client
    assert tc.get("/auth/options").json() == {"demo_login": False}
    assert tc.post("/auth/demo-login").status_code == 404


def test_demo_login_gives_read_only_session(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _ = client
    _enable(monkeypatch)
    assert tc.get("/auth/options").json() == {"demo_login": True}
    res = tc.post("/auth/demo-login")
    assert res.status_code == 200
    headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    me = tc.get("/auth/me", headers=headers).json()
    assert me["role"] == "viewer"
    assert tc.get("/shipments", headers=headers).status_code == 200
    assert tc.get("/users", headers=headers).status_code == 403
    # The refresh token works too, so the demo session survives a page reload.
    assert tc.post("/auth/refresh", json={"refresh_token": res.json()["refresh_token"]}).status_code == 200


def test_demo_user_has_no_usable_password(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _ = client
    _enable(monkeypatch)
    assert tc.post("/auth/demo-login").status_code == 200
    bad = tc.post("/auth/login", json={"email": "demo@portline.demo", "password": "DemoDemo!2026"})
    assert bad.status_code == 401


def test_demo_login_refuses_a_privileged_account(client: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _ = client
    _enable(monkeypatch, "admin@portline.demo")
    res = tc.post("/auth/demo-login")
    assert res.status_code == 500
    assert "demo_misconfigured" in res.text
