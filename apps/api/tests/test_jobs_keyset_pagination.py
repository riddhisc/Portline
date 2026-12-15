"""Keyset pagination of GET /api/jobs (opt-in: sort=updated_asc). Default behaviour is unchanged."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.core import ApiClient, Shipment
from app.services.security_hmac import generate_credentials, hash_key


def _api_key(db: Session) -> str:
    key, inbound, hook = generate_credentials()
    db.add(ApiClient(name="pager", api_key_hash=hash_key(key), inbound_secret=inbound,
                     webhook_url="http://t.local/e", webhook_secret=hook, scopes=["jobs:read"], active=True))
    db.commit()
    return key


def _seed(db: Session, count: int, same_timestamp: bool = False) -> None:
    base = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(count):
        ts = base if same_timestamp else base + timedelta(seconds=i)
        db.add(Shipment(ref=f"PG-{i:05d}", job_ref=f"JOB-PG-{i:05d}", cust="Pager Co", created_at=ts, updated_at=ts))
    db.commit()


def _walk(tc: TestClient, key: str, limit: int, **params) -> list[str]:
    refs, cursor = [], None
    for _ in range(100):
        q = {"sort": "updated_asc", "limit": limit, **params}
        if cursor:
            q["cursor"] = cursor
        res = tc.get("/api/jobs", params=q, headers={"X-Api-Key": key})
        assert res.status_code == 200, res.text
        assert isinstance(res.json(), list)  # body contract unchanged
        refs += [j["job_ref"] for j in res.json()]
        cursor = res.headers.get("X-Next-Cursor")
        if not cursor:
            return refs
    raise AssertionError("pagination did not terminate")


def test_walks_more_than_500_jobs_without_gaps_or_repeats(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    key = _api_key(db)
    _seed(db, 1201)
    refs = _walk(tc, key, 500, customer="Pager Co")
    assert len(refs) == 1201 and len(set(refs)) == 1201
    assert refs == sorted(refs)  # ascending (updated_at, job_ref)


def test_ties_on_updated_at_are_not_skipped(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    key = _api_key(db)
    _seed(db, 25, same_timestamp=True)
    refs = _walk(tc, key, 10, customer="Pager Co")
    assert len(refs) == 25 and len(set(refs)) == 25


def test_exact_multiple_of_limit_has_no_trailing_cursor(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    key = _api_key(db)
    _seed(db, 20)
    res = tc.get("/api/jobs", params={"sort": "updated_asc", "limit": 20, "customer": "Pager Co"}, headers={"X-Api-Key": key})
    assert len(res.json()) == 20 and "X-Next-Cursor" not in res.headers


def test_invalid_cursor_is_422(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    key = _api_key(db)
    res = tc.get("/api/jobs", params={"sort": "updated_asc", "cursor": "not-a-cursor"}, headers={"X-Api-Key": key})
    assert res.status_code == 422 and "invalid_cursor" in res.text


def test_default_listing_has_no_cursor_header(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    key = _api_key(db)
    _seed(db, 15)
    res = tc.get("/api/jobs", params={"limit": 5}, headers={"X-Api-Key": key})
    assert len(res.json()) == 5 and "X-Next-Cursor" not in res.headers


def test_updated_since_combines_with_pagination(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    key = _api_key(db)
    _seed(db, 30)
    since = (datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=20)).isoformat()
    refs = _walk(tc, key, 4, customer="Pager Co", updated_since=since)
    assert len(refs) == 10


def test_keyset_responses_always_declare_pagination_even_on_last_page(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    key = _api_key(db)
    _seed(db, 5)
    res = tc.get("/api/jobs", params={"sort": "updated_asc", "limit": 50, "customer": "Pager Co"}, headers={"X-Api-Key": key})
    assert res.headers.get("X-Pagination") == "keyset" and "X-Next-Cursor" not in res.headers
