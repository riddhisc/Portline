import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, TimestampMixin, new_uuid, utcnow


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="viewer")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Customer(Base, TimestampMixin):
    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    contact: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(64), nullable=False, default="")

    shipments: Mapped[list["Shipment"]] = relationship(back_populates="customer")


class Truck(Base, TimestampMixin):
    __tablename__ = "trucks"
    __table_args__ = (
        # One physical vehicle, one registration. Blank registrations (not yet entered) may repeat.
        Index(
            "uq_trucks_vehicle_registration",
            "vehicle_registration",
            unique=True,
            postgresql_where=text("vehicle_registration <> ''"),
            sqlite_where=text("vehicle_registration <> ''"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    legacy_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    cat: Mapped[str] = mapped_column(String(64), nullable=False)
    cap: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="img")
    src: Mapped[str | None] = mapped_column(Text, nullable=True)
    thumb: Mapped[str | None] = mapped_column(Text, nullable=True)
    make: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    vehicle_registration: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    photo_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    photo_mime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Available")
    region: Mapped[str] = mapped_column(String(64), nullable=False, default="Mumbai / JNPT")
    job: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    sample: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    assign: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    log: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)

    driver: Mapped["Driver | None"] = relationship(
        back_populates="truck", uselist=False, cascade="all, delete-orphan"
    )
    maint_records: Mapped[list["Maintenance"]] = relationship(
        back_populates="truck",
        cascade="all, delete-orphan",
        order_by="Maintenance.created_at.desc()",
    )
    shipments: Mapped[list["Shipment"]] = relationship(back_populates="truck")
    legs: Mapped[list["ShipmentLeg"]] = relationship(back_populates="truck")


class Driver(Base, TimestampMixin):
    __tablename__ = "drivers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    truck_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trucks.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), unique=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    license: Mapped[str] = mapped_column(String(64), nullable=False, default="")

    truck: Mapped["Truck"] = relationship(back_populates="driver")
    legs: Mapped[list["ShipmentLeg"]] = relationship(back_populates="driver")


class Maintenance(Base, TimestampMixin):
    __tablename__ = "maintenance"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    truck_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trucks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[str] = mapped_column(String(16), nullable=False)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Scheduled")
    notes: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    cost: Mapped[str] = mapped_column(String(32), nullable=False, default="")

    truck: Mapped["Truck"] = relationship(back_populates="maint_records")


class Shipment(Base, TimestampMixin):
    __tablename__ = "shipments"
    __table_args__ = (
        Index("ix_shipments_status", "status"),
        Index("ix_shipments_region", "region"),
        Index("ix_shipments_cust", "cust"),
        Index("ix_shipments_job_ref", "job_ref", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    ref: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    job_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False, default="Import")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Ordered")
    cust: Mapped[str] = mapped_column(String(255), nullable=False)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    contact: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    origin: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    dest: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    port: Mapped[str] = mapped_column(String(64), nullable=False, default="—")
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cargo: Mapped[str] = mapped_column(String(255), nullable=False, default="General cargo")
    hs: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    container_no: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    gstin: Mapped[str] = mapped_column(String(15), nullable=False, default="")
    eway_bill_no: Mapped[str] = mapped_column(String(12), nullable=False, default="")
    eway_generated_at: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cancel_reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    weight: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    pkgs: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    truck_type: Mapped[str] = mapped_column(String(64), nullable=False, default="Container truck")
    truck_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trucks.id", ondelete="SET NULL"), nullable=True
    )
    truck_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    eta: Mapped[str | None] = mapped_column(String(16), nullable=True)
    actual: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    delay: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    held_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    flags: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    notes: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)

    customer: Mapped["Customer | None"] = relationship(back_populates="shipments")
    truck: Mapped["Truck | None"] = relationship(back_populates="shipments")
    documents: Mapped[list["Document"]] = relationship(
        back_populates="shipment",
        cascade="all, delete-orphan",
        order_by="Document.added.desc()",
    )
    legs: Mapped[list["ShipmentLeg"]] = relationship(
        back_populates="shipment",
        cascade="all, delete-orphan",
        order_by="ShipmentLeg.seq.asc()",
    )
    events: Mapped[list["TrackingEvent"]] = relationship(
        back_populates="shipment",
        cascade="all, delete-orphan",
        order_by="TrackingEvent.occurred_at.desc()",
    )


class ShipmentLeg(Base, TimestampMixin):
    __tablename__ = "shipment_legs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    from_node: Mapped[str] = mapped_column(String(120), nullable=False)
    to_node: Mapped[str] = mapped_column(String(120), nullable=False)
    distance_km: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    planned_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    planned_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    truck_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trucks.id", ondelete="SET NULL"), nullable=True
    )
    driver_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("drivers.id", ondelete="SET NULL"), nullable=True
    )

    shipment: Mapped["Shipment"] = relationship(back_populates="legs")
    truck: Mapped["Truck | None"] = relationship(back_populates="legs")
    driver: Mapped["Driver | None"] = relationship(back_populates="legs")


class TrackingEvent(Base):
    __tablename__ = "tracking_events"
    __table_args__ = (
        Index("ix_tracking_events_job_ref", "job_ref"),
        Index("ix_tracking_events_occurred_at", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    leg_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shipment_legs.id", ondelete="SET NULL"), nullable=True
    )
    job_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="portline")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actor_role: Mapped[str] = mapped_column(String(16), nullable=False, default="")

    shipment: Mapped["Shipment"] = relationship(back_populates="events")


class PickupRequest(Base, TimestampMixin):
    __tablename__ = "pickup_requests"
    __table_args__ = (
        Index("ix_pickup_requests_job_ref", "job_ref"),
        Index("ix_pickup_requests_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    job_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    container_no: Mapped[str] = mapped_column(String(64), nullable=False)
    from_node: Mapped[str] = mapped_column(String(120), nullable=False)
    to_address: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    requested_by_system: Mapped[str] = mapped_column(String(32), nullable=False, default="fortline")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    truck_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trucks.id", ondelete="SET NULL"), nullable=True
    )


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        Index("ix_outbox_events_status", "status"),
        Index("ix_outbox_events_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    job_ref: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CommandIdempotency(Base, TimestampMixin):
    __tablename__ = "command_idempotency"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="in_progress")
    response: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)


class InboundEvent(Base):
    __tablename__ = "inbound_events"
    __table_args__ = (
        Index("ix_inbound_events_status", "status"),
        Index("ix_inbound_events_job_ref", "job_ref"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    job_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="received")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class ApiClient(Base, TimestampMixin):
    __tablename__ = "api_clients"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    api_key_hash: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    inbound_secret: Mapped[str] = mapped_column(String(255), nullable=False)
    webhook_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    webhook_secret: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    # Key Portline presents to the client's webhook (X-Api-Key). Stored in clear because it must be
    # sent; empty means "not configured" and delivery is refused (never a hardcoded fallback).
    webhook_api_key: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    scopes: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Document(Base, TimestampMixin):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ref: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    mime: Mapped[str] = mapped_column(String(128), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    added: Mapped[str] = mapped_column(String(64), nullable=False)
    # pending (quarantined, not downloadable) | clean | infected | unscanned (scanner disabled in dev)
    # | legacy_unscanned (stored before scanning existed; downloadable, flagged, should be rescanned)
    scan_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    scan_detail: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retention_class: Mapped[str] = mapped_column(String(16), nullable=False, default="operational")
    retain_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    delete_reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")

    shipment: Mapped["Shipment"] = relationship(back_populates="documents")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_email: Mapped[str] = mapped_column(String(255), nullable=False, default="system")
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(128), nullable=False)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )


class AssignmentHistory(Base):
    """Append-only record of every truck/driver assignment, reassignment and release."""

    __tablename__ = "assignment_history"
    __table_args__ = (
        Index("ix_assignment_history_ref", "ref"),
        Index("ix_assignment_history_truck", "truck_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    ref: Mapped[str] = mapped_column(String(64), nullable=False)
    job_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    truck_id: Mapped[str] = mapped_column(String(64), nullable=False)
    truck_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    driver_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    action: Mapped[str] = mapped_column(String(16), nullable=False)  # assigned | reassigned | released
    reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    region_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    truck_region: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    shipment_region: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
