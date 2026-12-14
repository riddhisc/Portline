from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.core import AuditLog


def _login(tc: TestClient, email: str, password: str) -> dict[str, str]:
    res = tc.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    tok = res.json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_health_and_auth_roles(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    assert tc.get("/health").status_code == 200

    # Unauthenticated blocked
    assert tc.get("/shipments").status_code == 401

    # Login + refresh
    res = tc.post("/auth/login", json={"email": "ops@portline.demo", "password": "OpsDemo!2026"})
    assert res.status_code == 200
    rt = res.json()["refresh_token"]
    ref_res = tc.post("/auth/refresh", json={"refresh_token": rt})
    assert ref_res.status_code == 200

    # Viewer cannot write
    vh = _login(tc, "viewer@portline.demo", "ViewerDemo!2026")
    assert tc.get("/shipments", headers=vh).status_code == 200
    assert (
        tc.post(
            "/shipments",
            headers=vh,
            json={"ref": "IMP-9999", "cust": "Test", "type": "Import"},
        ).status_code
        == 403
    )
    assert tc.post(
        "/jobs",
        headers=vh,
        json={"customer_name": "Viewer write", "origin": "A", "destination": "B"},
    ).status_code == 403

    # Admin can create user, ops cannot
    oh = _login(tc, "ops@portline.demo", "OpsDemo!2026")
    assert (
        tc.post(
            "/users",
            headers=oh,
            json={"email": "new@portline.demo", "password": "Password123!", "role": "ops"},
        ).status_code
        == 403
    )
    ah = _login(tc, "admin@portline.demo", "AdminDemo!2026")
    u_res = tc.post(
        "/users",
        headers=ah,
        json={"email": "new@portline.demo", "password": "Password123!", "role": "ops"},
    )
    assert u_res.status_code == 201


def test_shipments_fleet_documents_and_audit(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    oh = _login(tc, "ops@portline.demo", "OpsDemo!2026")

    # Seeded shipments & trucks present
    s_list = tc.get("/shipments", headers=oh)
    assert s_list.status_code == 200
    assert s_list.json()["total"] == 12

    t_list = tc.get("/trucks", headers=oh)
    assert t_list.status_code == 200
    assert len(t_list.json()) == 8

    # Bulk import
    bulk = tc.post(
        "/shipments/bulk",
        headers=oh,
        json={
            "shipments": [
                {
                    "ref": "IMP-5001",
                    "cust": "Rao Electronics",
                    "type": "Import",
                    "status": "Documentation",
                    "port": "JNPT",
                    "cargo": "LED panels",
                    "eta": "2026-11-20",
                }
            ]
        },
    )
    assert bulk.status_code == 201
    assert bulk.json()["added"] == 1

    # Assign available truck s1 -> IMP-5001
    asg = tc.post("/shipments/IMP-5001/assign", headers=oh, json={"truck_id": "s1"})
    assert asg.status_code == 200

    # Double-assign blocked without force
    asg2 = tc.post("/shipments/IMP-1005/assign", headers=oh, json={"truck_id": "s1", "force": False})
    assert asg2.status_code == 400

    # Maintenance blocked while assigned
    m_bad = tc.post(
        "/trucks/s1/maintenance",
        headers=oh,
        json={"date": "2026-12-01", "type": "Repair", "status": "In progress"},
    )
    assert m_bad.status_code == 422

    # Driver save
    drv = tc.put(
        "/trucks/s1/driver",
        headers=oh,
        json={"name": "Vikram", "phone": "+91 98200 22002", "license": "MH-02"},
    )
    assert drv.status_code == 200
    assert drv.json()["driver"]["name"] == "Vikram"

    # Document validation: bad magic bytes rejected
    bad_pdf = tc.post(
        "/shipments/IMP-5001/documents",
        headers=oh,
        data={"kind": "Commercial invoice"},
        files={"file": ("fake.pdf", b"not-a-pdf", "application/pdf")},
    )
    assert bad_pdf.status_code == 422

    # Valid PDF upload + duplicate check + download + delete
    good_pdf = tc.post(
        "/shipments/IMP-5001/documents",
        headers=oh,
        data={"kind": "Commercial invoice"},
        files={"file": ("inv.pdf", b"%PDF-1.4 test invoice", "application/pdf")},
    )
    assert good_pdf.status_code == 201
    doc_id = good_pdf.json()["id"]

    dup_pdf = tc.post(
        "/shipments/IMP-5001/documents",
        headers=oh,
        data={"kind": "Commercial invoice"},
        files={"file": ("inv.pdf", b"%PDF-1.4 test invoice", "application/pdf")},
    )
    assert dup_pdf.status_code == 409

    dl = tc.get(f"/documents/{doc_id}/download", headers=oh)
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF-1.4")

    # Delivering IMP-5001 auto-releases s1
    st = tc.post("/shipments/IMP-5001/status", headers=oh, json={"status": "Delivered", "note": "POD"})
    assert st.status_code == 200
    assert st.json()["truckId"] == ""

    trucks_after = tc.get("/trucks", headers=oh).json()
    s1 = [t for t in trucks_after if t["id"] == "s1"][0]
    assert s1["status"] == "Available" and s1["assign"] is None

    # Delete doc
    assert tc.delete(f"/documents/{doc_id}", headers=oh).status_code == 200

    # Audit log recorded writes
    audits = db.query(AuditLog).all()
    assert len(audits) >= 5
