"""Table-driven unit tests for India logistics domain validators.

Vectors:
- ISO 6346 container numbers (check digit)
- GSTIN (15 chars, Modulo 36 checksum)
- Indian vehicle registration (Standard state and BH series)
- E-way bill number (12 digits)
- E-way bill validity duration (boundaries around 200 km intervals)
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.services.rules import (
    calculate_eway_validity,
    validate_container_no,
    validate_eway_bill_no,
    validate_gstin,
    validate_vehicle_reg,
)


@pytest.mark.parametrize(
    ("container_no", "expected"),
    [
        # Standard valid ISO 6346 containers
        ("CSQU3054383", True),
        ("MSKU9023419", True),
        ("TCLU4412093", True),
        # Corrupted check digit (3 -> 4, 3 -> 0, 9 -> 2)
        ("CSQU3054384", False),
        ("CSQU3054380", False),
        ("MSKU9023412", False),
        # Corrupted serial number digit (8 -> 7)
        ("CSQU3054373", False),
        # Invalid format / length
        ("CSQ3054383", False),
        ("CSQU305438", False),
        ("CSQU30543839", False),
        ("12345678901", False),
        ("", False),
    ],
)
def test_iso_6346_container_validation(container_no: str, expected: bool) -> None:
    assert validate_container_no(container_no) == expected


@pytest.mark.parametrize(
    ("gstin", "expected"),
    [
        # Real valid GSTIN with Modulo 36 checksum
        ("27AABCU9603R1ZN", True),
        # Corrupted checksum digit (N -> M, N -> 1)
        ("27AABCU9603R1ZM", False),
        ("27AABCU9603R1Z1", False),
        # Invalid 14th entity character (must be Z)
        ("27AABCU9603R10N", False),
        # Length errors
        ("27AABCU9603R1Z", False),
        ("27AABCU9603R1ZNA", False),
        # Format errors
        ("999999999999999", False),
        ("", False),
    ],
)
def test_gstin_validation(gstin: str, expected: bool) -> None:
    assert validate_gstin(gstin) == expected


@pytest.mark.parametrize(
    ("reg_no", "expected"),
    [
        # Standard state vehicle registration
        ("MH04AB1234", True),
        ("MH-04-AB-1234", True),
        ("MH 04 AB 1234", True),
        ("DL1CAA1111", True),
        ("GJ01AB1234", True),
        ("KA05MJ9999", True),
        # Bharat (BH) series registration
        ("22 BH 1234 AA", True),
        ("22BH1234AA", True),
        ("23-BH-0001-JK", True),
        ("21BH9999ZZ", True),
        # Invalid registrations
        ("MH04A123", False),       # only 3 digits
        ("MH04AB12345", False),     # 5 digits
        ("22BH12345A", False),      # 5 digits for BH series
        ("BH1234AA", False),        # missing 2-digit year prefix
        ("21BH9999Z", False),       # BH series needs exactly two series letters
        ("23-BH-0001-A", False),    # one series letter only
        ("22BH1234AAA", False),     # three series letters
        ("22BH1234IA", False),      # letter I is not issued in the BH series
        ("22BH1234AO", False),      # letter O is not issued in the BH series
        ("INVALID123", False),
        ("", False),
    ],
)
def test_vehicle_reg_validation(reg_no: str, expected: bool) -> None:
    assert validate_vehicle_reg(reg_no) == expected


@pytest.mark.parametrize(
    ("eway_no", "expected"),
    [
        # Standard 12-digit Indian E-Way bill number
        ("121234567890", True),
        ("987654321098", True),
        ("1212-3456-7890", True),
        ("1212 3456 7890", True),
        # Invalid lengths / characters
        ("12123456789", False),     # 11 digits
        ("1212345678901", False),   # 13 digits
        ("ABCD34567890", False),    # contains letters
        ("", False),
    ],
)
def test_eway_bill_no_validation(eway_no: str, expected: bool) -> None:
    assert validate_eway_bill_no(eway_no) == expected


@pytest.mark.parametrize(
    ("distance_km", "expected_days"),
    [
        # Distance boundaries around 200 km multiples (default 200 km/day for normal cargo)
        (0.0, 1),
        (50.0, 1),
        (199.0, 1),
        (200.0, 1),        # Exactly 200 km -> 1 day
        (200.1, 2),        # > 200 km -> 2 days
        (399.9, 2),
        (400.0, 2),        # Exactly 400 km -> 2 days
        (400.1, 3),        # > 400 km -> 3 days
        (600.0, 3),        # Exactly 600 km -> 3 days
        (600.5, 4),        # > 600 km -> 4 days
    ],
)
def test_eway_validity_calculation_boundaries(distance_km: float, expected_days: int) -> None:
    generated_at = datetime(2026, 11, 27, 10, 0, 0, tzinfo=UTC)
    expiry = calculate_eway_validity(distance_km, generated_at, km_per_day=200)
    expected_expiry = generated_at + timedelta(days=expected_days)
    assert expiry == expected_expiry
