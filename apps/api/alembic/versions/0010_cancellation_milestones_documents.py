"""cancellation, milestone actors, document scan/retention, truck photo and unique registration

Revision ID: 0010_cancel_docs
Revises: 0009_region_override_history
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_cancel_docs"
down_revision: str | None = "0009_region_override_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    # Existing records are preserved. Registrations are normalised (trim, upper case) and, if two
    # trucks already share one, the migration stops with a clear message instead of guessing.
    bind.execute(sa.text("UPDATE trucks SET vehicle_registration = UPPER(TRIM(vehicle_registration)) WHERE vehicle_registration <> ''"))
    dups = bind.execute(
        sa.text("SELECT vehicle_registration FROM trucks WHERE vehicle_registration <> '' GROUP BY vehicle_registration HAVING COUNT(*) > 1")
    ).fetchall()
    if dups:
        raise RuntimeError(
            "Duplicate truck registrations must be fixed before this migration: "
            + ", ".join(sorted(r[0] for r in dups))
        )

    op.add_column("shipments", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("shipments", sa.Column("cancelled_by", sa.String(length=64), nullable=True))
    op.add_column("shipments", sa.Column("cancel_reason", sa.String(length=255), nullable=False, server_default=""))

    op.add_column("tracking_events", sa.Column("actor_id", sa.String(length=64), nullable=True))
    op.add_column("tracking_events", sa.Column("actor_role", sa.String(length=16), nullable=False, server_default=""))

    op.add_column("documents", sa.Column("scan_status", sa.String(length=20), nullable=False, server_default="legacy_unscanned"))
    op.add_column("documents", sa.Column("scan_detail", sa.String(length=255), nullable=False, server_default=""))
    op.add_column("documents", sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("retention_class", sa.String(length=16), nullable=False, server_default="operational"))
    op.add_column("documents", sa.Column("retain_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("deleted_by", sa.String(length=64), nullable=True))
    op.add_column("documents", sa.Column("delete_reason", sa.String(length=255), nullable=False, server_default=""))

    op.add_column("trucks", sa.Column("photo_path", sa.String(length=512), nullable=True))
    op.add_column("trucks", sa.Column("photo_mime", sa.String(length=64), nullable=True))
    op.create_index(
        "uq_trucks_vehicle_registration",
        "trucks",
        ["vehicle_registration"],
        unique=True,
        postgresql_where=sa.text("vehicle_registration <> ''"),
        sqlite_where=sa.text("vehicle_registration <> ''"),
    )


def downgrade() -> None:
    op.drop_index("uq_trucks_vehicle_registration", table_name="trucks")
    for table, cols in (
        ("trucks", ["photo_mime", "photo_path"]),
        ("documents", ["delete_reason", "deleted_by", "deleted_at", "retain_until", "retention_class", "scanned_at", "scan_detail", "scan_status"]),
        ("tracking_events", ["actor_role", "actor_id"]),
        ("shipments", ["cancel_reason", "cancelled_by", "cancelled_at"]),
    ):
        for c in cols:
            op.drop_column(table, c)
