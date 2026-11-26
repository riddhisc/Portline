from typing import Any

from sqlalchemy.orm import Session

from app.models.core import User
from app.repositories.core import AuditRepository


def log_audit(
    db: Session,
    actor: User | None,
    action: str,
    entity: str,
    entity_id: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    AuditRepository(db).record(
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else "system",
        action=action,
        entity=entity,
        entity_id=entity_id,
        before=before,
        after=after,
    )
