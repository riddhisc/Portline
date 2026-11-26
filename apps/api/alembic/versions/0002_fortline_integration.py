"""fortline integration schema: job_ref, legs, events, outbox, api_clients

Revision ID: 0002_fortline_integration
Revises: 0001_initial
Create Date: 2026-11-26 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_fortline_integration"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

    # Sequence for job_ref
    try:
        op.execute("CREATE SEQUENCE IF NOT EXISTS job_ref_seq START WITH 1 INCREMENT BY 1;")
    except Exception:
        pass

    # Add job_ref column
    op.add_column("shipments", sa.Column("job_ref", sa.String(length=64), nullable=True))

    # Backfill job_ref for existing shipments
    conn = op.get_bind()
    shipments = conn.execute(sa.text("SELECT id, ref FROM shipments ORDER BY created_at ASC")).fetchall()
    seq_num = 1
    for row in shipments:
        s_id, _ref = row[0], row[1]
        job_ref = f"JOB-2026-{seq_num:06d}"
        conn.execute(
            sa.text("UPDATE shipments SET job_ref = :job_ref WHERE id = :id"),
            {"job_ref": job_ref, "id": s_id},
        )
        seq_num += 1

    try:
        op.execute(f"SELECT setval('job_ref_seq', {seq_num});")
    except Exception:
        pass

    op.alter_column("shipments", "job_ref", nullable=False)
    op.create_index("ix_shipments_job_ref", "shipments", ["job_ref"], unique=True)

    # shipment_legs
    op.create_table(
        "shipment_legs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("shipment_id", sa.UUID(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("from_node", sa.String(length=120), nullable=False),
        sa.Column("to_node", sa.String(length=120), nullable=False),
        sa.Column("distance_km", sa.Integer(), nullable=False),
        sa.Column("planned_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("planned_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("truck_id", sa.UUID(), nullable=True),
        sa.Column("driver_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["driver_id"], ["drivers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["shipment_id"], ["shipments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["truck_id"], ["trucks.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_shipment_legs_shipment_id", "shipment_legs", ["shipment_id"], unique=False)

    # tracking_events
    op.create_table(
        "tracking_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("shipment_id", sa.UUID(), nullable=False),
        sa.Column("leg_id", sa.UUID(), nullable=True),
        sa.Column("job_ref", sa.String(length=64), nullable=False),
        sa.Column("type", sa.String(length=64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("payload", json_type, nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.ForeignKeyConstraint(["leg_id"], ["shipment_legs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["shipment_id"], ["shipments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("ix_tracking_events_job_ref", "tracking_events", ["job_ref"], unique=False)
    op.create_index("ix_tracking_events_occurred_at", "tracking_events", ["occurred_at"], unique=False)
    op.create_index("ix_tracking_events_shipment_id", "tracking_events", ["shipment_id"], unique=False)

    # pickup_requests
    op.create_table(
        "pickup_requests",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("job_ref", sa.String(length=64), nullable=False),
        sa.Column("container_no", sa.String(length=64), nullable=False),
        sa.Column("from_node", sa.String(length=120), nullable=False),
        sa.Column("to_address", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("requested_by_system", sa.String(length=32), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("truck_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["truck_id"], ["trucks.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_pickup_requests_job_ref", "pickup_requests", ["job_ref"], unique=False)
    op.create_index("ix_pickup_requests_status", "pickup_requests", ["status"], unique=False)

    # outbox_events
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("job_ref", sa.String(length=64), nullable=False),
        sa.Column("payload", json_type, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_index("ix_outbox_events_created_at", "outbox_events", ["created_at"], unique=False)
    op.create_index("ix_outbox_events_event_type", "outbox_events", ["event_type"], unique=False)
    op.create_index("ix_outbox_events_job_ref", "outbox_events", ["job_ref"], unique=False)
    op.create_index("ix_outbox_events_status", "outbox_events", ["status"], unique=False)

    # inbound_events
    op.create_table(
        "inbound_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("job_ref", sa.String(length=64), nullable=False),
        sa.Column("payload", json_type, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_index("ix_inbound_events_job_ref", "inbound_events", ["job_ref"], unique=False)
    op.create_index("ix_inbound_events_status", "inbound_events", ["status"], unique=False)

    # api_clients
    op.create_table(
        "api_clients",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("api_key_hash", sa.String(length=255), nullable=False),
        sa.Column("inbound_secret", sa.String(length=255), nullable=False),
        sa.Column("webhook_url", sa.String(length=512), nullable=False),
        sa.Column("webhook_secret", sa.String(length=255), nullable=False),
        sa.Column("scopes", json_type, nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("api_key_hash"),
        sa.UniqueConstraint("name"),
    )


def downgrade() -> None:
    op.drop_table("api_clients")
    op.drop_table("inbound_events")
    op.drop_table("outbox_events")
    op.drop_table("pickup_requests")
    op.drop_table("tracking_events")
    op.drop_table("shipment_legs")
    op.drop_index("ix_shipments_job_ref", table_name="shipments")
    op.drop_column("shipments", "job_ref")
    try:
        op.execute("DROP SEQUENCE IF EXISTS job_ref_seq;")
    except Exception:
        pass
