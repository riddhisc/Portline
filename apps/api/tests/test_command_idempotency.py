from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.core import CommandIdempotency
from app.services.jobs import check_and_store_idempotency


def test_command_idempotency_is_database_backed_and_replays(client: tuple[object, Session]) -> None:
    _tc, db = client
    calls = 0

    def create() -> dict[str, bool]:
        nonlocal calls
        calls += 1
        return {"ok": True}

    assert check_and_store_idempotency(db, "durable-key", b"body", create) == {"ok": True}
    db.expire_all()
    assert check_and_store_idempotency(db, "durable-key", b"body", create) == {"ok": True}
    assert calls == 1
    row = db.scalar(select(CommandIdempotency).where(CommandIdempotency.key == "durable-key"))
    assert row is not None
    assert row.status == "completed"
    assert row.response == {"ok": True}


def test_command_idempotency_rejects_hash_mismatch(client: tuple[object, Session]) -> None:
    _tc, db = client
    check_and_store_idempotency(db, "hash-key", b"one", lambda: {"ok": True})
    try:
        check_and_store_idempotency(db, "hash-key", b"two", lambda: {"ok": False})
    except AppError as exc:
        assert exc.code == "idempotency_conflict"
        assert exc.status_code == 409
    else:
        raise AssertionError("hash mismatch must be rejected")
