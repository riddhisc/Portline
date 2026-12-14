"""link drivers to authenticated users

Revision ID: 0005_driver_user
Revises: 0004_container_no
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_driver_user"
down_revision: str | None = "0004_container_no"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("drivers", sa.Column("user_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_drivers_user_id", "drivers", "users", ["user_id"], ["id"], ondelete="SET NULL")
    op.create_unique_constraint("uq_drivers_user_id", "drivers", ["user_id"])


def downgrade() -> None:
    op.drop_constraint("uq_drivers_user_id", "drivers", type_="unique")
    op.drop_constraint("fk_drivers_user_id", "drivers", type_="foreignkey")
    op.drop_column("drivers", "user_id")
