"""per-client webhook API key (replaces the hardcoded outbound header)

Revision ID: 0003_webhook_api_key
Revises: 0002_fortline_integration
Create Date: 2026-11-27 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_webhook_api_key"
down_revision: str | None = "0002_fortline_integration"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Existing clients get an empty key ("not configured"). Delivery is refused with a clear error
    # until a key is set (FORTLINE_WEBHOOK_API_KEY + seed, or `python -m app.cli webhook-key`).
    op.add_column(
        "api_clients",
        sa.Column("webhook_api_key", sa.String(length=255), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("api_clients", "webhook_api_key")
