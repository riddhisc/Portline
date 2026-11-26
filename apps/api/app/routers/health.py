from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
        row = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).first()
        if not row:
            raise AppError("not_ready", "Database migrations have not been applied.", 503)
    except AppError:
        raise
    except Exception as exc:
        raise AppError("not_ready", "Database is not ready.", 503) from exc
    return {"status": "ready", "migration": str(row[0])}
