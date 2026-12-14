"""persist transport compliance identifiers

Revision ID: 0007_compliance_fields
Revises: 0006_command_idempotency
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_compliance_fields"
down_revision: str | None = "0006_command_idempotency"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("trucks", sa.Column("vehicle_registration", sa.String(length=32), nullable=False, server_default=""))
    op.add_column("shipments", sa.Column("gstin", sa.String(length=15), nullable=False, server_default=""))
    op.add_column("shipments", sa.Column("eway_bill_no", sa.String(length=12), nullable=False, server_default=""))
    op.add_column("shipments", sa.Column("eway_generated_at", sa.String(length=32), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("shipments", "eway_generated_at")
    op.drop_column("shipments", "eway_bill_no")
    op.drop_column("shipments", "gstin")
    op.drop_column("trucks", "vehicle_registration")
