"""persist container numbers on shipments

Revision ID: 0004_container_no
Revises: 0003_webhook_api_key
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_container_no"
down_revision: str | None = "0003_webhook_api_key"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "shipments",
        sa.Column("container_no", sa.String(length=32), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("shipments", "container_no")
