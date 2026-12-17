from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.rules import (
    calculate_eway_validity,
    validate_container_no,
    validate_gstin,
    validate_vehicle_reg,
)

GOOD_GSTIN = "27AAPFU0939F1ZV"
GOOD_BOX = "CSQU3054383"  # ISO 6346 reference example


def _login(tc: TestClient) -> dict[str, str]:
    r = tc.post("/auth/login", json={"email": "ops@portline.demo", "password": "OpsDemo!2026"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_validators_known_values() -> None:
    assert validate_container_no(GOOD_BOX)
    assert not validate_container_no("CSQU3054384")  # wrong check digit
    assert not validate_container_no("CSQU305438")
    assert validate_gstin(GOOD_GSTIN)
    assert not validate_gstin("27AAPFU0939F1ZX")
    for ok in ("MH12AB1234", "MH-12-AB-1234", "DL 1 C 1234", "22BH1234AA"):
        assert validate_vehicle_reg(ok), ok
    for bad in ("MH12AB12", "22BH1234IO", "XX", ""):
        assert not validate_vehicle_reg(bad), bad
    from datetime import UTC, datetime
    t = datetime(2026, 1, 1, tzinfo=UTC)
    assert (calculate_eway_validity(200, t) - t).days == 1
    assert (calculate_eway_validity(201, t) - t).days == 2
    assert (calculate_eway_validity(0, t) - t).days == 1


def test_compliance_fields_persist_validate_and_keep_history(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _login(tc)
    body = {"ref": "CMP-1", "cust": "Co", "type": "Import", "port": "JNPT", "containerNo": GOOD_BOX, "gstin": GOOD_GSTIN, "ewayBillNo": "123456789012", "ewayGeneratedAt": "2026-12-01"}
    res = tc.post("/shipments", headers=h, json=body)
    assert res.status_code == 201, res.text
    got = tc.get("/shipments/CMP-1", headers=h).json()
    assert (got["containerNo"], got["gstin"], got["ewayBillNo"]) == (GOOD_BOX, GOOD_GSTIN, "123456789012")
    # Invalid values give a specific message and nothing is saved.
    bad = tc.post("/shipments", headers=h, json={**body, "ref": "CMP-2", "containerNo": "CSQU3054384"})
    assert bad.status_code == 422 and "container" in bad.text.lower()
    bad = tc.post("/shipments", headers=h, json={**body, "ref": "CMP-3", "gstin": "27AAPFU0939F1ZX"})
    assert bad.status_code == 422 and "gstin" in bad.text.lower()
    bad = tc.post("/shipments", headers=h, json={**body, "ref": "CMP-4", "ewayBillNo": "12345"})
    assert bad.status_code == 422
    assert tc.get("/shipments/CMP-2", headers=h).status_code == 404
    # Edits are stored and the previous value is kept in the shipment history.
    up = tc.patch("/shipments/CMP-1", headers=h, json={"ewayBillNo": "210987654321"})
    assert up.status_code == 200, up.text
    hist = " ".join(e["e"] for e in up.json()["history"])
    assert "123456789012" in hist and "210987654321" in hist
    assert tc.patch("/shipments/CMP-1", headers=h, json={"gstin": "bad"}).status_code == 422


def test_vehicle_registration_validated_on_truck_create(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _login(tc)
    base = {"name": "NewTruck", "cat": "Box truck", "cap": "8 t", "make": "Eicher", "region": "Mumbai / JNPT"}
    ok = tc.post("/trucks", headers=h, json={**base, "vehicleRegistration": "MH12AB1234"})
    assert ok.status_code == 201, ok.text
    assert ok.json()["vehicleRegistration"] == "MH12AB1234"
    assert tc.post("/trucks", headers=h, json={**base, "vehicleRegistration": "NOT-A-PLATE"}).status_code == 422


def _kind() -> str:
    from app.services.rules import DOC_KINDS
    return DOC_KINDS[0]


def _mk(tc: TestClient, h: dict[str, str], ref: str) -> None:
    assert tc.post("/shipments", headers=h, json={"ref": ref, "cust": "Co", "type": "Import", "status": "Documentation", "port": "JNPT"}).status_code == 201


def test_upload_rejects_bad_signature_ext_empty_and_oversize(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _login(tc)
    _mk(tc, h, "DOC-1")

    def up(name: str, data: bytes) -> int:
        return tc.post("/shipments/DOC-1/documents", headers=h, data={"kind": _kind()}, files={"file": (name, data, "application/pdf")}).status_code

    assert up("a.pdf", b"MZ\x90\x00 executable") == 422  # signature mismatch
    assert up("a.exe", b"%PDF-1.4") == 422  # extension not allowed
    assert up("a.pdf", b"") == 422
    assert up("a.pdf", b"%PDF-1.4" + b"0" * (10 * 1024 * 1024 + 1)) == 422
    assert up("../../etc/passwd.pdf", b"%PDF-1.4 ok") == 201  # path stripped, not traversed
    docs = tc.get("/shipments/DOC-1/documents", headers=h).json()
    assert docs[0]["name"] == "passwd.pdf"


def test_malware_scanner_required_fails_closed(client: tuple[TestClient, Session], monkeypatch) -> None:  # type: ignore[no-untyped-def]
    tc, _db = client
    h = _login(tc)
    _mk(tc, h, "DOC-2")
    monkeypatch.setenv("MALWARE_SCAN_REQUIRED", "true")
    get_settings.cache_clear()
    r = tc.post("/shipments/DOC-2/documents", headers=h, data={"kind": _kind()}, files={"file": ("a.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert r.status_code == 503 and r.json()["code"] == "scanner_unavailable"
    monkeypatch.delenv("MALWARE_SCAN_REQUIRED")
    get_settings.cache_clear()
    r = tc.post("/shipments/DOC-2/documents", headers=h, data={"kind": _kind()}, files={"file": ("a.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert r.status_code == 201


def test_clamav_verdicts(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import pytest

    from app.core.errors import AppError
    from app.services import malware

    class FakeSock:
        def __init__(self, reply: bytes) -> None:
            self.reply, self.sent = reply, b""
        def __enter__(self): return self  # noqa: E704
        def __exit__(self, *a): return False  # noqa: E704
        def sendall(self, d: bytes) -> None: self.sent += d  # noqa: E704
        def recv(self, n: int) -> bytes:
            r, self.reply = self.reply, b""
            return r

    monkeypatch.setenv("CLAMAV_HOST", "clam.local")
    get_settings.cache_clear()
    monkeypatch.setattr(malware.socket, "create_connection", lambda *a, **k: FakeSock(b"stream: OK\0"))
    malware.scan_upload(b"clean")
    monkeypatch.setattr(malware.socket, "create_connection", lambda *a, **k: FakeSock(b"stream: Eicar-Test FOUND\0"))
    with pytest.raises(AppError) as e:
        malware.scan_upload(b"bad")
    assert e.value.code == "malware_detected"
    get_settings.cache_clear()
