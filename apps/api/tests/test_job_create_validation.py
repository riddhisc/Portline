"""POST /api/jobs must never fail with a database error for values a caller can reasonably send."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import Shipment


def _token(tc: TestClient) -> dict[str, str]:
    res = tc.post("/api/auth/login", json={"email": "admin@portline.demo", "password": "AdminDemo!2026"})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "customer_name": "Sahyadri Exports Pvt Ltd",
        "type": "Export",
        "origin": "Pune",
        "destination": "JNPT",
        "port": "JNPT",
        "truck_type": "Container truck",
    }
    body.update(overrides)
    return body


@pytest.mark.parametrize(
    ("eta_in", "eta_stored"),
    [
        ("2026-12-05", "2026-12-05"),
        ("2026-12-05T10:30:00Z", "2026-12-05"),
        ("2026-12-05T10:30:00+05:30", "2026-12-05"),
        ("2026-12-05T10:30:00.123456+00:00", "2026-12-05"),
        (None, None),
        ("", None),
    ],
)
def test_eta_accepts_date_and_iso_datetime(
    client: tuple[TestClient, Session], eta_in: str | None, eta_stored: str | None
) -> None:
    tc, db = client
    body = _body() if eta_in is None else _body(eta=eta_in)
    res = tc.post("/api/jobs", json=body, headers=_token(tc))
    assert res.status_code == 201, res.text
    job_ref = res.json()["job_ref"]
    sh = db.scalar(select(Shipment).where(Shipment.job_ref == job_ref))
    assert sh is not None
    assert sh.eta == eta_stored


@pytest.mark.parametrize("bad_eta", ["not-a-date", "2026-13-45", "05/12/2026", "tomorrow"])
def test_bad_eta_is_422_not_500(client: tuple[TestClient, Session], bad_eta: str) -> None:
    tc, _db = client
    res = tc.post("/api/jobs", json=_body(eta=bad_eta), headers=_token(tc))
    assert res.status_code == 422, res.text
    assert "eta" in res.text


@pytest.mark.parametrize(("field", "length"), [("hs", 33), ("cargo", 256), ("truck_type", 65)])
def test_values_longer_than_their_column_are_422(
    client: tuple[TestClient, Session], field: str, length: int
) -> None:
    tc, _db = client
    res = tc.post("/api/jobs", json=_body(**{field: "x" * length}), headers=_token(tc))
    assert res.status_code == 422, res.text
    assert field in res.text


def test_values_at_the_limit_are_accepted(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    res = tc.post(
        "/api/jobs",
        json=_body(hs="9" * 32, cargo="c" * 255, truck_type="t" * 64),
        headers=_token(tc),
    )
    assert res.status_code == 201, res.text


@pytest.mark.parametrize("container_no", ["CSQU3054384", "NOT-A-CONTAINER"])
def test_invalid_container_number_is_rejected(client: tuple[TestClient, Session], container_no: str) -> None:
    tc, _db = client
    res = tc.post("/api/jobs", json=_body(container_no=container_no), headers=_token(tc))
    assert res.status_code == 422, res.text
    assert "container_no" in res.text


def test_valid_container_number_is_normalized(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    res = tc.post("/api/jobs", json=_body(container_no="csqu3054383"), headers=_token(tc))
    assert res.status_code == 201, res.text
    assert res.json()["container_no"] == "CSQU3054383"


def test_database_value_errors_are_422_not_500() -> None:
    import asyncio

    from app.core.errors import data_error_handler

    resp = asyncio.run(data_error_handler(None, Exception("value too long")))  # type: ignore[arg-type]
    assert resp.status_code == 422
    assert b"invalid_value" in resp.body
