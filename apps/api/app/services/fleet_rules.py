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
from app.models.core import Shipment, Truck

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


def check_assignment_compatibility(sh: Shipment, truck: Truck, force: bool = False) -> None:
    settings = get_settings()
    if settings.fleet_enforce_truck_type and sh.truck_type and truck.cat != sh.truck_type:
        raise AppError(
            "truck_type_mismatch",
            f"{truck.name} is a {truck.cat}; {sh.ref} requires a {sh.truck_type}.",
            422,
        )
    if settings.fleet_enforce_region and not force and sh.region and truck.region != sh.region:
        raise AppError(
            "region_mismatch",
            f"{truck.name} operates in {truck.region}; {sh.ref} is in {sh.region}.",
            422,
        )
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
