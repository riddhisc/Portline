from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PDF = b"%PDF-1.4 pod"


def _login(tc: TestClient, email: str, pw: str) -> dict[str, str]:
    res = tc.post("/auth/login", json={"email": email, "password": pw})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _setup(tc: TestClient) -> dict[str, dict[str, str]]:
    """Two trucks, two drivers with logins, one job each."""
    ops = _login(tc, "ops@portline.demo", "OpsDemo!2026")
    adm = _login(tc, "admin@portline.demo", "AdminDemo!2026")
    for ref, truck, email in (("DRV-A", "s1", "a@drivers.example.com"), ("DRV-B", "s7", "b@drivers.example.com")):
        assert tc.post("/shipments", headers=ops, json={"ref": ref, "cust": "Co", "type": "Import", "status": "Documentation", "port": "JNPT"}).status_code == 201
        assert tc.put(f"/trucks/{truck}/driver", headers=ops, json={"name": f"Driver {ref}", "phone": "+91 98200 22002", "license": "MH-02"}).status_code == 200
        acct = tc.post(f"/trucks/{truck}/driver/account", headers=adm, json={"email": email, "password": "DriverPass!2026"})
        assert acct.status_code == 201, acct.text
        assert tc.post(f"/shipments/{ref}/assign", headers=ops, json={"truck_id": truck}).status_code == 200
    return {"ops": ops, "adm": adm, "a": _login(tc, "a@drivers.example.com", "DriverPass!2026"), "b": _login(tc, "b@drivers.example.com", "DriverPass!2026")}


def test_driver_only_sees_their_own_job_and_truck(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _setup(tc)
    listing = tc.get("/shipments", headers=h["a"]).json()
    assert [s["ref"] for s in listing["items"]] == ["DRV-A"]
    assert tc.get("/shipments/DRV-A", headers=h["a"]).status_code == 200
    other = tc.get("/shipments/DRV-B", headers=h["a"])
    assert other.status_code == 404  # same as a missing job: no existence oracle
    assert tc.get("/shipments/NOPE-1", headers=h["a"]).status_code == 404
    trucks = tc.get("/trucks", headers=h["a"]).json()
    assert [t["id"] for t in trucks] == ["s1"]


def test_driver_cannot_use_ops_endpoints(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _setup(tc)
    a = h["a"]
    assert tc.post("/shipments/DRV-A/status", headers=a, json={"status": "Customs", "note": ""}).status_code == 403
    assert tc.post("/shipments/DRV-A/assign", headers=a, json={"truck_id": "s7", "force": True}).status_code == 403
    assert tc.post("/trucks/s7/release", headers=a).status_code == 403
    assert tc.patch("/shipments/DRV-B", headers=a, json={"cargo": "x"}).status_code == 403
    assert tc.delete("/shipments/DRV-A", headers=a).status_code == 403
    assert tc.post("/users", headers=a, json={"email": "x@example.com", "password": "Password123!", "role": "admin"}).status_code == 403
    assert tc.post("/trucks/s1/driver/account", headers=h["ops"], json={"email": "z@example.com"}).status_code == 403  # admin only


def test_driver_document_access_is_scoped(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _setup(tc)
    up = tc.post("/shipments/DRV-A/documents", headers=h["a"], data={"kind": "Proof of delivery"}, files={"file": ("pod.pdf", PDF, "application/pdf")})
    up_ok = up.status_code == 201
    if not up_ok:  # kind name must match DOC_KINDS; fall back to whatever the server lists
        assert up.status_code == 422
        from app.services.rules import DOC_KINDS
        up = tc.post("/shipments/DRV-A/documents", headers=h["a"], data={"kind": DOC_KINDS[0]}, files={"file": ("pod.pdf", PDF, "application/pdf")})
    assert up.status_code == 201, up.text
    doc_id = up.json()["id"]
    from app.services.rules import DOC_KINDS
    # Other driver: list, upload and download all forbidden.
    assert tc.get("/shipments/DRV-A/documents", headers=h["b"]).status_code == 403
    assert tc.post("/shipments/DRV-A/documents", headers=h["b"], data={"kind": DOC_KINDS[0]}, files={"file": ("x.pdf", b"%PDF-1.4 other", "application/pdf")}).status_code == 403
    assert tc.get(f"/documents/{doc_id}/download", headers=h["b"]).status_code == 403
    # Owner can download; headers are hardened.
    ok = tc.get(f"/documents/{doc_id}/download", headers=h["a"])
    assert ok.status_code == 200 and ok.content == PDF
    assert ok.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in ok.headers["cache-control"]
    # Drivers can never delete; unauthenticated gets 401.
    assert tc.delete(f"/documents/{doc_id}", headers=h["a"]).status_code == 403
    assert tc.get(f"/documents/{doc_id}/download").status_code == 401


def test_driver_link_validation(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    h = _setup(tc)
    ops, adm = h["ops"], h["adm"]
    me = tc.get("/auth/me", headers=h["a"]).json()
    # Linking one driver login to a second truck is rejected.
    clash = tc.put("/trucks/s6/driver", headers=ops, json={"name": "Dup", "phone": "+91 98200 22003", "license": "MH-03", "user_id": me["id"]})
    assert clash.status_code == 409
    # Non-driver accounts cannot be linked.
    viewer = tc.post("/users", headers=adm, json={"email": "v2@example.com", "password": "Password123!", "role": "viewer"}).json()
    bad = tc.put("/trucks/s6/driver", headers=ops, json={"name": "Dup", "phone": "+91 98200 22003", "license": "MH-03", "user_id": viewer["id"]})
    assert bad.status_code == 422
    # Second provisioning attempt for the same driver, and duplicate emails, are rejected.
    assert tc.post("/trucks/s1/driver/account", headers=adm, json={"email": "again@example.com"}).status_code == 409
    assert tc.put("/trucks/s6/driver", headers=ops, json={"name": "New", "phone": "+91 98200 22004", "license": "MH-04"}).status_code == 200
    assert tc.post("/trucks/s6/driver/account", headers=adm, json={"email": "a@drivers.example.com"}).status_code == 409


def test_provisioned_password_is_not_stored_or_audited(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    adm = _login(tc, "admin@portline.demo", "AdminDemo!2026")
    ops = _login(tc, "ops@portline.demo", "OpsDemo!2026")
    tc.put("/trucks/s1/driver", headers=ops, json={"name": "Vik", "phone": "+91 98200 22002", "license": "MH-02"})
    res = tc.post("/trucks/s1/driver/account", headers=adm, json={"email": "gen@drivers.example.com"})
    assert res.status_code == 201
    temp = res.json()["temporary_password"]
    assert len(temp) >= 12
    from sqlalchemy import select

    from app.models.core import AuditLog, User
    user = db.scalar(select(User).where(User.email == "gen@drivers.example.com"))
    assert user is not None and user.role == "driver" and temp not in user.password_hash
    assert all(temp not in str(a.after) for a in db.scalars(select(AuditLog)))
    assert _login(tc, "gen@drivers.example.com", temp)
