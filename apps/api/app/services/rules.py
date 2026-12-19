"""Pure business rules ported from legacy/index.html."""

import re
from datetime import UTC, date, datetime
from typing import Any

PORTS: dict[str, str] = {
    "JNPT": "Mumbai / JNPT",
    "Mundra": "Gujarat / Mundra",
    "Delhi ICD": "Delhi NCR",
    "Chennai": "Chennai",
    "Kolkata": "Kolkata",
}

SEQ: list[str] = [
    "Ordered",
    "Documentation",
    "Customs",
    "In transit",
    "Out for Delivery",
    "Delivered",
]

ALL_STATUSES: set[str] = set(SEQ) | {"Held"}

DOC_KINDS: list[str] = [
    "Commercial invoice",
    "Packing list",
    "Bill of lading",
    "Certificate of origin",
    "Customs document",
    "Lorry receipt",
    "E-way bill",
    "Shipping bill",
    "Bill of entry",
    "Proof of delivery",
    "Other",
]

ALLOWED_EXT: dict[str, str] = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "txt": "text/plain",
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

MAX_DOC_BYTES = 10 * 1048576
MAX_DOCS_PER_SHIPMENT = 25

TRUCK_CATEGORIES = [
    "Container truck",
    "Box truck",
    "Flatbed",
    "Refrigerated",
    "Tanker",
    "Van",
]
MAINT_TYPES = ["Routine service", "Repair", "Inspection", "Tyres"]
MAINT_STATUSES = ["Scheduled", "In progress", "Done"]


def now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def today_iso(today: date | None = None) -> str:
    return (today or date.today()).isoformat()


def normalize_port(value: str | None) -> str | None:
    v = (value or "").lower()
    if re.search(r"jnpt|nhava|jawahar", v):
        return "JNPT"
    if "mundra" in v:
        return "Mundra"
    if re.search(r"chennai|madras", v):
        return "Chennai"
    if re.search(r"kolkata|calcutta|haldia", v):
        return "Kolkata"
    if re.search(r"delhi|icd|tughlak", v):
        return "Delhi ICD"
    return None


def compute_delay(status: str, actual: str, eta: str | None) -> int:
    if status != "Delivered" or not actual or not eta:
        return 0
    try:
        d_actual = date.fromisoformat(actual[:10])
        d_eta = date.fromisoformat(eta[:10])
    except ValueError:
        return 0
    return max(0, (d_actual - d_eta).days)


def compute_flags(
    existing_flags: list[str],
    hs: str,
    region: str | None,
    eta: str | None,
) -> list[str]:
    auto_flags: list[str] = []
    if not hs:
        auto_flags.append("Missing HS code")
    if not region:
        auto_flags.append("Unknown port")
    if not eta:
        auto_flags.append("No date")
    managed = {"Missing HS code", "Unknown port", "No date", "Invalid date", "Type unclear"}
    kept = [x for x in (existing_flags or []) if x not in managed and x not in auto_flags]
    return kept + auto_flags


def apply_status_transition(
    shipment: dict[str, Any],
    new_status: str,
    note: str = "",
    today: str | None = None,
) -> tuple[bool, str]:
    if new_status not in ALL_STATUSES:
        return False, f"Invalid status: {new_status}"
    cur_status = shipment["status"]
    if new_status == cur_status:
        return False, f"The status is already {new_status}."

    td = today or today_iso()
    if new_status == "Held" and cur_status != "Held":
        shipment["heldFrom"] = cur_status if cur_status in SEQ else shipment.get("heldFrom")
    if cur_status == "Held" and new_status != "Held":
        shipment["heldFrom"] = None

    if new_status == "Delivered" and not shipment.get("actual"):
        shipment["actual"] = td
    if cur_status == "Delivered" and new_status != "Delivered":
        shipment["actual"] = ""

    entry = f"Status: {cur_status} → {new_status}" + (f" ({note})" if note else "")
    shipment.setdefault("history", []).insert(0, {"t": now_iso(), "e": entry})
    shipment["status"] = new_status
    shipment["region"] = PORTS.get(shipment.get("port") or "")
    shipment["delay"] = compute_delay(
        new_status, shipment.get("actual") or "", shipment.get("eta")
    )
    shipment["flags"] = compute_flags(
        shipment.get("flags") or [],
        shipment.get("hs") or "",
        shipment["region"],
        shipment.get("eta"),
    )
    return True, f"Status updated to {new_status}."


def validate_shipment_edit(
    cust: str,
    email: str,
    weight: str,
    pkgs: str,
    actual: str,
    status: str,
    today: str | None = None,
) -> list[str]:
    errors: list[str] = []
    td = today or today_iso()
    if not (cust or "").strip():
        errors.append("Customer name is required.")
    if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email.strip()):
        errors.append("Enter a valid email address.")
    if weight:
        try:
            if float(weight) < 0:
                errors.append("Weight must be a number, 0 or more.")
        except ValueError:
            errors.append("Weight must be a number, 0 or more.")
    if pkgs:
        try:
            if float(pkgs) < 0:
                errors.append("Packages must be a number, 0 or more.")
        except ValueError:
            errors.append("Packages must be a number, 0 or more.")
    if actual and actual > td:
        errors.append("Actual delivery cannot be in the future.")
    if status == "Delivered" and not actual:
        errors.append("A delivered shipment needs an actual delivery date.")
    return errors


def required_docs(shipment_type: str, status: str) -> list[str]:
    base = (
        ["Commercial invoice", "Packing list", "Bill of lading"]
        if shipment_type == "Import"
        else ["Commercial invoice", "Packing list", "Certificate of origin"]
    )
    if status in {"Customs", "In transit", "Out for Delivery", "Delivered", "Held"}:
        base.append("Customs document")
    return base


def docs_due(status: str) -> bool:
    return status in {"Documentation", "Customs", "In transit", "Out for Delivery", "Held"}


def missing_docs(shipment_type: str, status: str, uploaded_kinds: set[str]) -> list[str]:
    if not docs_due(status):
        return []
    return [k for k in required_docs(shipment_type, status) if k not in uploaded_kinds]


def is_late(status: str, eta: str | None, today: str | None = None) -> int:
    if status == "Delivered" or not eta:
        return 0
    td = today or today_iso()
    if eta >= td:
        return 0
    try:
        return (date.fromisoformat(td) - date.fromisoformat(eta[:10])).days
    except ValueError:
        return 0


def needs_attention(
    status: str,
    eta: str | None,
    flags: list[str],
    shipment_type: str,
    uploaded_kinds: set[str],
    today: str | None = None,
) -> bool:
    if status == "Delivered":
        return False
    if status == "Held":
        return True
    if is_late(status, eta, today) > 0:
        return True
    if flags:
        return True
    return len(missing_docs(shipment_type, status, uploaded_kinds)) > 0


def clean_filename(name: str) -> str:
    base = re.split(r"[\\/]", name or "file")[-1]
    cleaned = re.sub(r'[\x00-\x1f<>:"|?*]', "_", base).strip()
    if len(cleaned) > 120:
        dot = cleaned.rfind(".")
        cleaned = cleaned[:100] + (cleaned[dot:] if dot > -1 else "")
    return cleaned or "file"


def sniff_magic_bytes(data: bytes, ext: str) -> bool:
    if ext == "pdf":
        return data[:4] == b"%PDF"
    if ext == "png":
        return len(data) >= 4 and data[:4] == b"\x89PNG"
    if ext in {"jpg", "jpeg"}:
        return len(data) >= 3 and data[:3] == b"\xff\xd8\xff"
    if ext == "webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if ext in {"xlsx", "docx"}:
        return len(data) >= 2 and data[:2] == b"PK"
    if ext in {"txt", "csv"}:
        return b"\x00" not in data[:1024]
    return False


def validate_driver_input(name: str, phone: str, license_no: str) -> list[str]:
    errors: list[str] = []
    if len(name) > 60:
        errors.append("Driver name is too long.")
    if phone and not re.match(r"^[+\d][\d\s()-]{6,19}$", phone):
        errors.append("Enter a valid phone number.")
    if len(license_no) > 30:
        errors.append("Licence number is too long.")
    return errors


def validate_maintenance_input(
    date_str: str,
    maint_type: str,
    status: str,
    notes: str,
    cost: str,
    is_assigned: bool,
    truck_name: str,
    assign_ref: str | None = None,
) -> list[str]:
    errors: list[str] = []
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        errors.append("Choose a date.")
    if maint_type not in MAINT_TYPES:
        errors.append("Choose a type.")
    if status not in MAINT_STATUSES:
        errors.append("Choose a status.")
    if len(notes) > 300:
        errors.append("Notes are limited to 300 characters.")
    if cost:
        try:
            if float(cost) < 0:
                errors.append("Cost must be a number, 0 or more.")
        except ValueError:
            errors.append("Cost must be a number, 0 or more.")
    if status == "In progress" and is_assigned:
        errors.append(
            f"Release {truck_name} from {assign_ref or 'its shipment'} before starting maintenance."
        )
    return errors


# --- India Domain Logistics Validators ---

_ISO6346_LETTER_VALS: dict[str, int] = {
    "A": 10, "B": 12, "C": 13, "D": 14, "E": 15, "F": 16, "G": 17, "H": 18, "I": 19, "J": 20,
    "K": 21, "L": 23, "M": 24, "N": 25, "O": 26, "P": 27, "Q": 28, "R": 29, "S": 30, "T": 31,
    "U": 32, "V": 34, "W": 35, "X": 36, "Y": 37, "Z": 38
}


def validate_container_no(container_no: str) -> bool:
    """Validate ISO 6346 container number (4 letters + 7 digits including check digit)."""
    raw = (container_no or "").strip().upper()
    if not re.match(r"^[A-Z]{4}\d{7}$", raw):
        return False
    
    total = 0
    for idx in range(10):
        char = raw[idx]
        val = int(char) if char.isdigit() else _ISO6346_LETTER_VALS.get(char, 0)
        total += val * (2 ** idx)
    
    check_digit = total % 11
    if check_digit == 10:
        check_digit = 0
    return int(raw[10]) == check_digit


_STANDARD_VEHICLE_RE = re.compile(r"^[A-Z]{2}[ -]?[0-9]{1,2}[ -]?[A-Z]{1,3}[ -]?[0-9]{4}$")
# Bharat (BH) series: YY BH #### XX. Exactly two series letters; I and O are not issued.
# (Verify against the current MoRTH notification before relying on this for production.)
_BHARAT_SERIES_RE = re.compile(r"^[0-9]{2}[ -]?BH[ -]?[0-9]{4}[ -]?[A-HJ-NP-Z]{2}$")


def validate_vehicle_reg(reg_no: str) -> bool:
    """Validate Indian motor vehicle registration (standard state format or BH Bharat series)."""
    clean = (reg_no or "").strip().upper()
    return bool(_STANDARD_VEHICLE_RE.match(clean) or _BHARAT_SERIES_RE.match(clean))


_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_GSTIN_MAP = {c: i for i, c in enumerate(_GSTIN_CHARS)}


def validate_gstin(gstin: str) -> bool:
    """Validate Indian 15-character Goods and Services Tax Identification Number (GSTIN) with Modulo 36 check digit."""
    code = (gstin or "").strip().upper()
    if not re.match(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$", code):
        return False
    
    factor = 1
    total = 0
    for i in range(14):
        char = code[i]
        val = _GSTIN_MAP[char]
        product = val * factor
        quotient, remainder = divmod(product, 36)
        total += quotient + remainder
        factor = 2 if factor == 1 else 1

    check_code = (36 - (total % 36)) % 36
    expected_char = _GSTIN_CHARS[check_code]
    return code[14] == expected_char


def calculate_eway_validity(
    distance_km: float,
    generated_at: datetime,
    km_per_day: int = 200,
) -> datetime:
    """Calculate E-way bill expiry date based on distance (standard cargo default: 200 km/day)."""
    import math
    from datetime import timedelta
    days = max(1, math.ceil(distance_km / max(1, km_per_day)))
    return generated_at + timedelta(days=days)


def validate_eway_bill_no(eway_no: str) -> bool:
    """Validate standard 12-digit Indian E-Way Bill Number."""
    clean = re.sub(r"[\s-]", "", str(eway_no or ""))
    return bool(re.match(r"^\d{12}$", clean))



def validate_requested_truck_type(value: str | None) -> str:
    """Explicit mapping of requested vehicle categories (D8). Unknown values are rejected, never guessed.

    Empty means "not specified" and is kept as is. A valid category with no compatible truck is fine:
    the job simply stays unassigned.
    """
    from app.services.fleet_rules import COMPATIBLE_TRUCK_TYPES, canonical_truck_type

    if value is None or not value.strip():
        return value or ""
    canon = canonical_truck_type(value)
    if canon not in COMPATIBLE_TRUCK_TYPES:
        raise ValueError(
            f"Unsupported vehicle category '{value.strip()}'. Supported categories: "
            + ", ".join(COMPATIBLE_TRUCK_TYPES)
            + "."
        )
    return canon
