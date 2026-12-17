"""region override details on assignment history

Revision ID: 0009_region_override_history
Revises: 0008_assignment_history
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_region_override_history"
down_revision: str | None = "0008_assignment_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("assignment_history", sa.Column("region_override", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("assignment_history", sa.Column("truck_region", sa.String(length=64), nullable=False, server_default=""))
    op.add_column("assignment_history", sa.Column("shipment_region", sa.String(length=64), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("assignment_history", "shipment_region")
    op.drop_column("assignment_history", "truck_region")
    op.drop_column("assignment_history", "region_override")
