"""Assignment compatibility rules.

Units (decided here, documented in PORTLINE_FINAL_FUNCTIONAL_AUDIT.md):
  * truck.cap is a free-text payload capacity in tonnes, e.g. "28 t", "1.5 t", "12 tonnes".
  * shipment.weight is gross cargo weight in kilograms (the UI label is "Weight (kg)").

The three checks are switchable (FLEET_ENFORCE_*) because the business matrix (which truck
categories may carry which cargo, which regions may serve which ports) has not been supplied.
When a switch is on, a value that cannot be parsed is rejected rather than silently allowed.
"""

import re

from app.core.config import get_settings
from app.core.errors import AppError
from app.models.core import Shipment, Truck, User

_CAP_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(t|tn|tonne|tonnes|ton|tons|kg)?\s*$", re.IGNORECASE)


def parse_capacity_tonnes(text: str | None) -> float | None:
    m = _CAP_RE.match(text or "")
    if not m:
        return None
    value = float(m.group(1))
    return value / 1000 if (m.group(2) or "t").lower() == "kg" else value


def parse_weight_kg(text: str | None) -> float | None:
    m = re.match(r"^\s*(\d+(?:[.,]\d+)*)\s*(kg|kgs|t|tonne|tonnes)?\s*$", (text or "").replace(",", ""), re.IGNORECASE)
    if not m:
        return None
    value = float(m.group(1))
    return value * 1000 if (m.group(2) or "kg").lower().startswith("t") else value


# Explicit vehicle-type compatibility. Each canonical category is compatible with itself only
# (strict match, decided 2026-12-17). Aliases only normalise spelling of the SAME category; they do
# not make one category substitute for another. Any other substitution needs a business decision.
TRUCK_TYPE_ALIASES: dict[str, str] = {
    "container": "Container truck",
    "container lorry": "Container truck",
    "box": "Box truck",
    "closed body": "Box truck",
    "flat bed": "Flatbed",
    "flatbed truck": "Flatbed",
    "reefer": "Refrigerated",
    "refrigerated truck": "Refrigerated",
    "tanker truck": "Tanker",
}
COMPATIBLE_TRUCK_TYPES: dict[str, frozenset[str]] = {
    c: frozenset({c}) for c in ("Container truck", "Box truck", "Flatbed", "Refrigerated", "Tanker", "Van")
}
OVERRIDE_ROLES = frozenset({"admin", "ops"})
MIN_OVERRIDE_REASON = 10


def canonical_truck_type(value: str | None) -> str:
    v = " ".join((value or "").split())
    return TRUCK_TYPE_ALIASES.get(v.lower(), next((c for c in COMPATIBLE_TRUCK_TYPES if c.lower() == v.lower()), v))


def types_compatible(requested: str | None, truck_cat: str | None) -> bool:
    req, cat = canonical_truck_type(requested), canonical_truck_type(truck_cat)
    return cat in COMPATIBLE_TRUCK_TYPES.get(req, frozenset({req}))


def check_assignment_compatibility(
    sh: Shipment,
    truck: Truck,
    actor: User | None = None,
    region_override: bool = False,
    region_override_reason: str = "",
) -> dict[str, str] | None:
    """Raise when the assignment breaks an enabled rule. Returns override details when a region
    mismatch was knowingly overridden (to be written to the assignment history), else None.

    Region override is separate from the truck-reassignment ``force`` flag: it needs an admin or ops
    user and a written reason. Vehicle type and capacity can never be overridden.
    """
    settings = get_settings()
    if settings.fleet_enforce_truck_type and sh.truck_type and not types_compatible(sh.truck_type, truck.cat):
        raise AppError(
            "truck_type_mismatch",
            f"{truck.name} is a {truck.cat}; {sh.ref} requires a {sh.truck_type}.",
            422,
        )
    override: dict[str, str] | None = None
    if settings.fleet_enforce_region and sh.region and truck.region != sh.region:
        if not region_override:
            raise AppError(
                "region_mismatch",
                f"{truck.name} operates in {truck.region}; {sh.ref} is in {sh.region}. "
                "An admin or ops user can override this with a written reason.",
                422,
            )
        if actor is None or actor.role not in OVERRIDE_ROLES:
            raise AppError("override_not_permitted", "Only admin or ops users can override a region mismatch.", 403)
        reason = (region_override_reason or "").strip()
        if len(reason) < MIN_OVERRIDE_REASON:
            raise AppError(
                "override_reason_required",
                f"Explain why the region rule is being overridden (at least {MIN_OVERRIDE_REASON} characters).",
                422,
            )
        override = {"truck_region": truck.region, "shipment_region": sh.region, "reason": reason[:255]}
    if settings.fleet_enforce_capacity and (sh.weight or "").strip():
        cap = parse_capacity_tonnes(truck.cap)
        load_kg = parse_weight_kg(sh.weight)
        if cap is None or load_kg is None:
            raise AppError(
                "capacity_unverifiable",
                "Truck capacity (tonnes) or shipment weight (kg) could not be read, so capacity cannot be checked.",
                422,
            )
        if load_kg > cap * 1000:
            raise AppError(
                "capacity_exceeded",
                f"{sh.ref} weighs {load_kg:g} kg but {truck.name} carries {cap:g} t.",
                422,
            )
    return override
