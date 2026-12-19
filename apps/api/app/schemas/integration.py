import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.rules import (
    validate_container_no,
    validate_eway_bill_no,
    validate_gstin,
    validate_requested_truck_type,
)


class ContractVersionOut(BaseModel):
    schema_version: str = "1"
    name: str = "portline"
    description: str = "Portline road logistics and fleet integration service"


class EventEnvelope(BaseModel):
    schema_version: str = "1"
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    job_ref: str
    event_type: str
    occurred_at: datetime = Field(default_factory=lambda: datetime.utcnow())
    source: Literal["portline", "fortline"] = "portline"
    data: dict[str, Any] = Field(default_factory=dict)


class JobLegOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    seq: int
    from_node: str
    to_node: str
    distance_km: int
    planned_start: datetime | None = None
    planned_end: datetime | None = None
    actual_start: datetime | None = None
    actual_end: datetime | None = None
    truck_id: uuid.UUID | None = None
    driver_id: uuid.UUID | None = None


class TrackingEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_ref: str
    type: str
    event_type: str | None = None
    occurred_at: datetime
    source: str
    payload: dict[str, Any]
    location: dict[str, Any] | None = None
    idempotency_key: str | None = None
    actor_id: str | None = None
    actor_role: str = ""

    @model_validator(mode="after")
    def populate_aliases(self) -> "TrackingEventOut":
        if not self.event_type:
            self.event_type = self.type
        if self.location is None and self.payload and "location" in self.payload:
            self.location = self.payload.get("location")
        return self


class JobOut(BaseModel):
    job_ref: str
    ref: str
    type: str
    status: str
    customer_name: str
    origin: str
    destination: str
    port: str
    region: str | None = None
    cargo: str
    hs: str = ""
    container_no: str | None = None
    truck_type: str
    truck_id: str = ""
    truck_name: str = ""
    vehicle_registration: str = ""
    gstin: str = ""
    eway_bill_no: str = ""
    eway_generated_at: str = ""
    eta: str | None = None
    actual: str = ""
    delay: int = 0
    held_from: str | None = None
    cancelled_at: datetime | None = None
    cancel_reason: str = ""
    created_at: datetime
    updated_at: datetime


class JobCreate(BaseModel):
    customer_name: str = Field(min_length=1, max_length=255)
    type: Literal["Import", "Export"] = "Import"
    origin: str = Field(min_length=1, max_length=120)
    destination: str = Field(min_length=1, max_length=120)
    port: str = Field(default="JNPT", max_length=64)
    cargo: str = "General cargo"
    cargo_description: str | None = None
    hs: str = ""
    container_no: str | None = None
    truck_type: str = "Container truck"
    eta: str | None = None
    weight_kg: float | None = None
    # Local format/checksum validation only; nothing is verified with GST or NIC systems.
    gstin: str = ""
    eway_bill_no: str = ""
    eway_generated_at: str = ""

    @field_validator("truck_type")
    @classmethod
    def validate_job_truck_type(cls, value: str) -> str:
        return validate_requested_truck_type(value)

    @field_validator("gstin")
    @classmethod
    def validate_job_gstin(cls, value: str) -> str:
        clean = value.strip().upper()
        if clean and not validate_gstin(clean):
            raise ValueError("gstin must be a valid GSTIN format and checksum")
        return clean

    @field_validator("eway_bill_no")
    @classmethod
    def validate_job_eway(cls, value: str) -> str:
        clean = value.replace(" ", "").replace("-", "")
        if clean and not validate_eway_bill_no(clean):
            raise ValueError("eway_bill_no must be a 12-digit E-Way Bill number")
        return clean

    @model_validator(mode="before")
    @classmethod
    def normalize_job_create(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "cargo_description" in data and ("cargo" not in data or not data["cargo"]):
                data["cargo"] = data["cargo_description"]
        return data

    @field_validator("eta")
    @classmethod
    def normalize_eta(cls, value: str | None) -> str | None:
        """The ETA is stored as a plain date (YYYY-MM-DD, a 16-character column).

        Accept a date or an ISO 8601 date-time (for example 2026-12-05T10:30:00Z, which is what other
        systems usually send) and keep the date part. Anything else is a 422, never a database error.
        """
        if value is None or not value.strip():
            return None
        text = value.strip()
        try:
            if len(text) == 10:
                return date.fromisoformat(text).isoformat()
            return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
        except ValueError as exc:
            raise ValueError("eta must be a date (YYYY-MM-DD) or an ISO 8601 date-time") from exc

    @field_validator("container_no")
    @classmethod
    def validate_container_number(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        clean = value.strip().upper()
        if not validate_container_no(clean):
            raise ValueError("container_no must be a valid ISO 6346 container number")
        return clean

    @field_validator("hs", "cargo", "truck_type")
    @classmethod
    def limit_text_length(cls, value: str, info: Any) -> str:
        # Mirror the database column sizes so a too-long value is a 422, not a 500.
        limits = {"hs": 32, "cargo": 255, "truck_type": 64}
        limit = limits[info.field_name]
        if len(value) > limit:
            raise ValueError(f"{info.field_name} must be at most {limit} characters")
        return value


class JobAssignTruckRequest(BaseModel):
    truck_id: str
    force: bool = False
    # Region override is for signed-in admin/ops users only; partner API clients cannot use it.
    region_override: bool = False
    region_override_reason: str = Field(default="", max_length=255)


class TrackingEventCreate(BaseModel):
    type: str = ""
    event_type: str | None = None
    occurred_at: datetime | None = None
    source: Literal["portline", "fortline", "driver"] = "driver"
    payload: dict[str, Any] = Field(default_factory=dict)
    location: dict[str, Any] | None = None
    odometer_km: float | None = None
    note: str | None = None
    idempotency_key: str | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_tracking_create(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "event_type" in data and not data.get("type"):
                data["type"] = data["event_type"]
            elif "type" in data and not data.get("event_type"):
                data["event_type"] = data["type"]
            if "payload" not in data:
                data["payload"] = {}
            if "location" in data and "location" not in data["payload"]:
                data["payload"]["location"] = data["location"]
            if "note" in data and "note" not in data["payload"]:
                data["payload"]["note"] = data["note"]
            if "odometer_km" in data and "odometer_km" not in data["payload"]:
                data["payload"]["odometer_km"] = data["odometer_km"]
        return data


class PickupRequestCreate(BaseModel):
    job_ref: str
    container_no: str
    from_node: str
    to_address: str
    requested_by_system: str = "fortline"

    @field_validator("container_no")
    @classmethod
    def validate_container_number(cls, value: str) -> str:
        clean = value.strip().upper()
        if not validate_container_no(clean):
            raise ValueError("container_no must be a valid ISO 6346 container number")
        return clean


class PickupRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_ref: str
    container_no: str
    from_node: str
    to_address: str
    status: str
    requested_by_system: str
    requested_at: datetime
    truck_id: uuid.UUID | None = None


class AvailableTruckOut(BaseModel):
    id: str
    name: str
    cat: str
    cap: str
    region: str
    status: str
    driver_name: str
    driver_phone: str


class ApiClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    webhook_url: str = Field(default="", max_length=512)
    scopes: list[str] = Field(default_factory=lambda: ["jobs:read", "jobs:write", "events:write"])


class ApiClientCreatedResponse(BaseModel):
    name: str
    api_key: str
    inbound_secret: str
    webhook_secret: str
    scopes: list[str]


class ApiClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    webhook_url: str
    scopes: list[str]
    active: bool
    last_used_at: datetime | None = None


class OutboxEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_id: uuid.UUID
    event_type: str
    job_ref: str
    payload: dict[str, Any]
    status: str
    attempts: int
    next_attempt_at: datetime
    last_error: str | None = None
    created_at: datetime
    delivered_at: datetime | None = None


class JobCancelRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=255)
