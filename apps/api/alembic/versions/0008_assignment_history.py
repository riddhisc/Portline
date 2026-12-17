"""assignment history and stale idempotency index

Revision ID: 0008_assignment_history
Revises: 0007_compliance_fields
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_assignment_history"
down_revision: str | None = "0007_compliance_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assignment_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ref", sa.String(length=64), nullable=False),
        sa.Column("job_ref", sa.String(length=64), nullable=True),
        sa.Column("truck_id", sa.String(length=64), nullable=False),
        sa.Column("truck_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("driver_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("actor_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_assignment_history_ref", "assignment_history", ["ref"])
    op.create_index("ix_assignment_history_truck", "assignment_history", ["truck_id"])


def downgrade() -> None:
    op.drop_index("ix_assignment_history_truck", table_name="assignment_history")
    op.drop_index("ix_assignment_history_ref", table_name="assignment_history")
    op.drop_table("assignment_history")
