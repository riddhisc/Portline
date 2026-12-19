from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.services.rules import (
    validate_container_no,
    validate_eway_bill_no,
    validate_gstin,
    validate_vehicle_reg,
)

Role = Literal["admin", "ops", "driver", "viewer"]


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    role: Role
    active: bool
    created_at: datetime


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: Role = "ops"
    active: bool = True


class UserUpdate(BaseModel):
    role: Role | None = None
    active: bool | None = None


class HistoryEntry(BaseModel):
    t: str
    e: str


class NoteEntry(BaseModel):
    t: str
    txt: str


class DriverOut(BaseModel):
    user_id: UUID | None = None
    name: str = ""
    phone: str = ""
    license: str = ""


class MaintOut(BaseModel):
    id: str
    date: str
    type: str
    status: str
    notes: str = ""
    cost: str = ""


class MaintCreate(BaseModel):
    date: str
    type: str
    status: str = "Scheduled"
    notes: str = ""
    cost: str = ""


class MaintUpdate(BaseModel):
    status: str


class TruckOut(BaseModel):
    id: str
    name: str
    cat: str
    cap: str = ""
    kind: str = "img"
    src: str | None = None
    thumb: str | None = None
    make: str = ""
    vehicleRegistration: str = ""
    photoUrl: str | None = None
    status: str = "Available"
    region: str = "Mumbai / JNPT"
    job: str = ""
    sample: bool = False
    driver: DriverOut = Field(default_factory=DriverOut)
    assign: dict[str, Any] | None = None
    maint: list[MaintOut] = Field(default_factory=list)
    log: list[HistoryEntry] = Field(default_factory=list)


class TruckCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    cat: str
    cap: str = ""
    kind: str = "img"
    src: str | None = None
    thumb: str | None = None
    make: str = ""
    vehicleRegistration: str = ""
    status: str = "Available"
    region: str = "Mumbai / JNPT"
    job: str = ""

    @field_validator("vehicleRegistration")
    @classmethod
    def validate_registration(cls, value: str) -> str:
        clean = value.strip().upper()
        if clean and not validate_vehicle_reg(clean):
            raise ValueError("vehicleRegistration must be a valid Indian registration number")
        return clean


class TruckUpdate(BaseModel):
    status: str | None = None
    region: str | None = None
    job: str | None = None
    vehicleRegistration: str | None = None

    @field_validator("vehicleRegistration")
    @classmethod
    def validate_registration(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return value
        clean = value.strip().upper()
        if not validate_vehicle_reg(clean):
            raise ValueError("vehicleRegistration must be a valid Indian registration number")
        return clean


class ShipmentOut(BaseModel):
    ref: str
    type: str
    status: str
    cust: str
    contact: str = ""
    email: str = ""
    phone: str = ""
    origin: str = ""
    dest: str = ""
    port: str = "—"
    region: str | None = None
    cargo: str = "General cargo"
    hs: str = ""
    containerNo: str = ""
    gstin: str = ""
    ewayBillNo: str = ""
    ewayGeneratedAt: str = ""
    weight: str = ""
    pkgs: str = ""
    truckType: str = "Container truck"
    truckId: str = ""
    truckName: str = ""
    eta: str | None = None
    actual: str = ""
    delay: int = 0
    heldFrom: str | None = None
    flags: list[str] = Field(default_factory=list)
    notes: list[NoteEntry] = Field(default_factory=list)
    history: list[HistoryEntry] = Field(default_factory=list)


class ShipmentCreate(BaseModel):
    ref: str = Field(min_length=1, max_length=64)
    type: str = "Import"
    status: str = "Ordered"
    cust: str = Field(min_length=1, max_length=255)
    contact: str = ""
    email: str = ""
    phone: str = ""
    origin: str = ""
    dest: str = ""
    port: str = "—"
    region: str | None = None
    cargo: str = "General cargo"
    hs: str = ""
    containerNo: str = ""
    gstin: str = ""
    ewayBillNo: str = ""
    ewayGeneratedAt: str = ""
    weight: str = ""
    pkgs: str = ""
    truckType: str = "Container truck"

    @field_validator("truckType")
    @classmethod
    def _check_truck_type(cls, value: str) -> str:
        from app.services.rules import validate_requested_truck_type

        return validate_requested_truck_type(value)
    eta: str | None = None
    actual: str = ""
    delay: int = 0
    heldFrom: str | None = None
    flags: list[str] = Field(default_factory=list)
    notes: list[NoteEntry] = Field(default_factory=list)
    history: list[HistoryEntry] = Field(default_factory=list)

    @field_validator("containerNo")
    @classmethod
    def validate_container_number(cls, value: str) -> str:
        clean = value.strip().upper()
        if clean and not validate_container_no(clean):
            raise ValueError("containerNo must be a valid ISO 6346 container number")
        return clean

    @field_validator("gstin")
    @classmethod
    def validate_gstin_value(cls, value: str) -> str:
        clean = value.strip().upper()
        if clean and not validate_gstin(clean):
            raise ValueError("gstin must be a valid GSTIN format and checksum")
        return clean

    @field_validator("ewayBillNo")
    @classmethod
    def validate_eway_value(cls, value: str) -> str:
        clean = value.replace(" ", "").replace("-", "")
        if clean and not validate_eway_bill_no(clean):
            raise ValueError("ewayBillNo must be a 12-digit E-Way Bill number")
        return clean


class ShipmentUpdate(BaseModel):
    cust: str | None = None
    contact: str | None = None
    email: str | None = None
    phone: str | None = None
    origin: str | None = None
    dest: str | None = None
    port: str | None = None
    cargo: str | None = None
    hs: str | None = None
    containerNo: str | None = None
    gstin: str | None = None
    ewayBillNo: str | None = None
    ewayGeneratedAt: str | None = None
    weight: str | None = None
    pkgs: str | None = None
    truckType: str | None = None

    @field_validator("truckType")
    @classmethod
    def _check_truck_type(cls, value: str | None) -> str | None:
        from app.services.rules import validate_requested_truck_type

        return value if value is None else validate_requested_truck_type(value)
    eta: str | None = None
    actual: str | None = None

    @field_validator("containerNo")
    @classmethod
    def validate_container_number(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return value
        clean = value.strip().upper()
        if not validate_container_no(clean):
            raise ValueError("containerNo must be a valid ISO 6346 container number")
        return clean

    @field_validator("gstin")
    @classmethod
    def validate_gstin_value(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return value
        clean = value.strip().upper()
        if not validate_gstin(clean):
            raise ValueError("gstin must be a valid GSTIN format and checksum")
        return clean

    @field_validator("ewayBillNo")
    @classmethod
    def validate_eway_value(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return value
        clean = value.replace(" ", "").replace("-", "")
        if not validate_eway_bill_no(clean):
            raise ValueError("ewayBillNo must be a 12-digit E-Way Bill number")
        return clean


class StatusUpdateRequest(BaseModel):
    status: str
    note: str = Field(default="", max_length=200)


class NoteCreateRequest(BaseModel):
    txt: str = Field(min_length=1, max_length=500)


class AssignRequest(BaseModel):
    truck_id: str | None = None
    ref: str | None = None
    force: bool = False  # reassign a truck that is already assigned elsewhere (not a region override)
    region_override: bool = False  # separate: allow a cross-region assignment (admin/ops, reason required)
    region_override_reason: str = Field(default="", max_length=255)


class BulkImportRequest(BaseModel):
    shipments: list[ShipmentCreate]


class BulkImportResponse(BaseModel):
    added: int
    refs: list[str]


class ShipmentListResponse(BaseModel):
    items: list[ShipmentOut]
    total: int
    page: int
    page_size: int


class DocumentOut(BaseModel):
    id: str
    ref: str
    kind: str
    name: str
    size: int
    mime: str
    sha256: str
    added: str
    scanStatus: str = "clean"
    scannedAt: str | None = None
    retentionClass: str = "operational"
    retainUntil: str | None = None
    deletedAt: str | None = None


class DocumentAuditOut(BaseModel):
    at: str
    action: str
    actor: str
    detail: dict[str, object] | None = None


class ActionMessage(BaseModel):
    ok: bool
    msg: str
