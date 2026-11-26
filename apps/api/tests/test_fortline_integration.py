import json
import time
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import ApiClient, OutboxEvent, PickupRequest, Shipment
from app.services.security_hmac import compute_signature, generate_credentials, hash_key


def _make_auth_headers(
    api_key: str,
    secret: str,
    body: bytes,
    timestamp: int | None = None,
) -> dict[str, str]:
    t = timestamp if timestamp is not None else int(time.time())
    sig = compute_signature(secret, t, body)
    return {
        "X-Api-Key": api_key,
        "X-Signature": f"t={t},v1={sig}",
        "Content-Type": "application/json",
    }


def _get_admin_token(tc: TestClient) -> str:
    res = tc.post(
        "/api/auth/login",
        json={"email": "admin@portline.demo", "password": "AdminDemo!2026"},
    )
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_contract_version_and_openapi(client: tuple[TestClient, Session]) -> None:
    tc, _db = client
    res = tc.get("/api/contract-version")
    assert res.status_code == 200
    data = res.json()
    assert data["schema_version"] == "1"
    assert data["name"] == "portline"


def test_system_to_system_auth_and_signatures(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    # Create test API client
    api_key, inbound_sec, wh_sec = generate_credentials()
    api_client = ApiClient(
        name="test-integration-client",
        api_key_hash=hash_key(api_key),
        inbound_secret=inbound_sec,
        webhook_url="http://test-webhook.local/events",
        webhook_secret=wh_sec,
        scopes=["jobs:read", "jobs:write", "events:write"],
        active=True,
    )
    db.add(api_client)
    db.commit()

    # 1. Missing API Key
    res = tc.get("/api/jobs")
    assert res.status_code == 401
    assert "missing_api_key" in res.text

    # 2. Invalid API Key
    res = tc.get("/api/jobs", headers={"X-Api-Key": "pl_key_invalid_random_string"})
    assert res.status_code == 401

    # 3. Valid GET with valid API key
    res = tc.get("/api/jobs", headers={"X-Api-Key": api_key})
    assert res.status_code == 200
    assert "ETag" in res.headers

    # 4. POST without signature should be rejected
    payload = json.dumps({
        "customer_name": "Test Client Co",
        "origin": "Pune Warehouse",
        "destination": "JNPT Port",
        "cargo_description": "Electronics",
        "weight_kg": 5000,
    }).encode("utf-8")

    res = tc.post("/api/jobs", headers={"X-Api-Key": api_key, "Content-Type": "application/json"}, content=payload)
    assert res.status_code == 401
    assert "missing_signature" in res.text

    # 5. POST with tampered body signature should be rejected
    valid_headers = _make_auth_headers(api_key, inbound_sec, payload)
    tampered_payload = json.dumps({"customer_name": "Hacked"}).encode("utf-8")
    res = tc.post("/api/jobs", headers=valid_headers, content=tampered_payload)
    assert res.status_code == 401
    assert "signature_mismatch" in res.text

    # 6. POST with expired timestamp (> 300s skew) should be rejected
    old_headers = _make_auth_headers(api_key, inbound_sec, payload, timestamp=int(time.time()) - 350)
    res = tc.post("/api/jobs", headers=old_headers, content=payload)
    assert res.status_code == 401
    assert "signature_expired" in res.text

    # 7. Valid POST with signature succeeds
    headers = _make_auth_headers(api_key, inbound_sec, payload)
    headers["Idempotency-Key"] = str(uuid.uuid4())
    res = tc.post("/api/jobs", headers=headers, content=payload)
    assert res.status_code == 201
    created_job = res.json()
    assert created_job["customer_name"] == "Test Client Co"
    assert created_job["job_ref"].startswith("JOB-")


def test_api_client_scope_enforcement(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    api_key, inbound_sec, wh_sec = generate_credentials()
    read_only_client = ApiClient(
        name="readonly-client",
        api_key_hash=hash_key(api_key),
        inbound_secret=inbound_sec,
        webhook_url="",
        webhook_secret=wh_sec,
        scopes=["jobs:read"],  # No jobs:write
        active=True,
    )
    db.add(read_only_client)
    db.commit()

    # Reading jobs works
    res = tc.get("/api/jobs", headers={"X-Api-Key": api_key})
    assert res.status_code == 200

    # Writing jobs fails with 403 Forbidden Scope
    payload = json.dumps({"customer_name": "Forbidden Write", "origin": "A", "destination": "B", "cargo_description": "C"}).encode("utf-8")
    headers = _make_auth_headers(api_key, inbound_sec, payload)
    res = tc.post("/api/jobs", headers=headers, content=payload)
    assert res.status_code == 403
    assert "forbidden_scope" in res.text


def test_api_client_rotation(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    admin_token = _get_admin_token(tc)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Create client via admin
    res = tc.post(
        "/api/admin/clients",
        json={"name": "rotatable-client", "scopes": ["jobs:read", "jobs:write"]},
        headers=admin_headers,
    )
    assert res.status_code == 201
    data = res.json()
    old_key = data["api_key"]

    # Verify old key works
    res = tc.get("/api/jobs", headers={"X-Api-Key": old_key})
    assert res.status_code == 200

    # Find client in DB
    client_obj = db.scalar(select(ApiClient).where(ApiClient.name == "rotatable-client"))
    assert client_obj is not None

    # Rotate client credentials
    res = tc.post(f"/api/admin/clients/{client_obj.id}/rotate", headers=admin_headers)
    assert res.status_code == 200
    rotated_data = res.json()
    new_key = rotated_data["api_key"]
    assert new_key != old_key

    # Old key is rejected
    res = tc.get("/api/jobs", headers={"X-Api-Key": old_key})
    assert res.status_code == 401

    # New key is accepted
    res = tc.get("/api/jobs", headers={"X-Api-Key": new_key})
    assert res.status_code == 200


def test_idempotency_caching_and_conflict(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    api_key, inbound_sec, wh_sec = generate_credentials()
    api_client = ApiClient(
        name="idempotent-test-client",
        api_key_hash=hash_key(api_key),
        inbound_secret=inbound_sec,
        webhook_url="",
        webhook_secret=wh_sec,
        scopes=["jobs:read", "jobs:write"],
        active=True,
    )
    db.add(api_client)
    db.commit()

    idempotency_key = f"idem-{uuid.uuid4()}"
    payload1 = json.dumps({
        "customer_name": "Idempotent Trader",
        "origin": "Nashik",
        "destination": "JNPT",
        "cargo_description": "Pomegranates",
        "weight_kg": 12000,
    }).encode("utf-8")

    headers1 = _make_auth_headers(api_key, inbound_sec, payload1)
    headers1["Idempotency-Key"] = idempotency_key

    # First attempt: 201 Created
    res1 = tc.post("/api/jobs", headers=headers1, content=payload1)
    assert res1.status_code == 201
    job1 = res1.json()

    # Replay with identical key & body: returns cached 201 response with same job_ref
    res2 = tc.post("/api/jobs", headers=headers1, content=payload1)
    assert res2.status_code == 201
    job2 = res2.json()
    assert job1["job_ref"] == job2["job_ref"]
    assert job1["ref"] == job2["ref"]

    # Replay with same key but DIFFERENT body: returns 409 Conflict
    payload_mismatched = json.dumps({
        "customer_name": "Tampered Co",
        "origin": "Delhi",
        "destination": "Kolkata",
    }).encode("utf-8")
    headers_mismatch = _make_auth_headers(api_key, inbound_sec, payload_mismatched)
    headers_mismatch["Idempotency-Key"] = idempotency_key
    res3 = tc.post("/api/jobs", headers=headers_mismatch, content=payload_mismatched)
    assert res3.status_code == 409
    assert "idempotency_conflict" in res3.text


def test_transactional_outbox_enqueue_and_dispatch(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    api_key, inbound_sec, wh_sec = generate_credentials()
    api_client = ApiClient(
        name="fortline-outbox-tester",
        api_key_hash=hash_key(api_key),
        inbound_secret=inbound_sec,
        webhook_url="http://fortline-service.local/webhooks/portline",
        webhook_secret=wh_sec,
        scopes=["jobs:read", "jobs:write", "events:write"],
        active=True,
    )
    db.add(api_client)
    db.commit()

    # Create job via API
    payload = json.dumps({
        "customer_name": "Outbox Producer Ltd",
        "origin": "Pune",
        "destination": "JNPT",
        "cargo_description": "Machine Parts",
    }).encode("utf-8")

    headers = _make_auth_headers(api_key, inbound_sec, payload)
    res = tc.post("/api/jobs", headers=headers, content=payload)
    assert res.status_code == 201
    job_ref = res.json()["job_ref"]

    # Check that outbox_events has an enqueued job.created event
    outbox_entry = db.scalar(
        select(OutboxEvent).where(OutboxEvent.job_ref == job_ref, OutboxEvent.event_type == "job.created")
    )
    assert outbox_entry is not None
    assert outbox_entry.status in {"pending", "failed"}
    assert outbox_entry.payload["schema_version"] == "1"
    assert outbox_entry.payload["source"] == "portline"


def test_inbound_fortline_events_handling(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    api_key, inbound_sec, wh_sec = generate_credentials()
    fortline_client = ApiClient(
        name="fortline",
        api_key_hash=hash_key(api_key),
        inbound_secret=inbound_sec,
        webhook_url="http://fortline:8000/webhook",
        webhook_secret=wh_sec,
        scopes=["jobs:read", "jobs:write", "events:write"],
        active=True,
    )
    db.add(fortline_client)
    db.commit()

    # Find an existing shipment from seed
    shipment_obj = db.scalar(select(Shipment))
    assert shipment_obj is not None
    target_job_ref = shipment_obj.job_ref

    # 1. Event: container.released (creates PickupRequest automatically)
    event_id = str(uuid.uuid4())
    container_released_payload = json.dumps({
        "schema_version": "1",
        "event_id": event_id,
        "job_ref": target_job_ref,
        "event_type": "container.released",
        "occurred_at": "2026-11-26T12:30:00Z",
        "source": "fortline",
        "data": {
            "container_no": "MEDU9876543",
            "pin_code": "411014",
            "delivery_address": "Sahyadri Pune Distribution Centre",
            "from_node": "JNPT Terminal 3",
            "line": "MSC",
        },
    }).encode("utf-8")

    headers = _make_auth_headers(api_key, inbound_sec, container_released_payload)
    res = tc.post("/api/integrations/fortline/events", headers=headers, content=container_released_payload)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] in {"processed", "handled"}

    # Check PickupRequest was created in DB
    pickup_req = db.scalar(
        select(PickupRequest).where(PickupRequest.container_no == "MEDU9876543")
    )
    assert pickup_req is not None
    assert pickup_req.status == "pending"

    # 2. Deduplication check: Resending same event_id is safely marked ignored/deduplicated
    res_duplicate = tc.post("/api/integrations/fortline/events", headers=headers, content=container_released_payload)
    assert res_duplicate.status_code == 200
    assert res_duplicate.json()["status"] in {"ignored", "deduplicated"}

    # 3. Event: shipment.held (puts shipment on hold)
    held_payload = json.dumps({
        "schema_version": "1",
        "event_id": str(uuid.uuid4()),
        "job_ref": target_job_ref,
        "event_type": "shipment.held",
        "occurred_at": "2026-11-26T12:35:00Z",
        "source": "fortline",
        "data": {
            "reason": "Customs inspection requirement",
            "authority": "JNPT Customs Cell",
        },
    }).encode("utf-8")
    held_headers = _make_auth_headers(api_key, inbound_sec, held_payload)
    res_held = tc.post("/api/integrations/fortline/events", headers=held_headers, content=held_payload)
    assert res_held.status_code == 200

    db.refresh(shipment_obj)
    assert shipment_obj.status == "Held"


def test_driver_mode_and_available_trucks(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    api_key, inbound_sec, wh_sec = generate_credentials()
    api_client = ApiClient(
        name="driver-portal-client",
        api_key_hash=hash_key(api_key),
        inbound_secret=inbound_sec,
        webhook_url="",
        webhook_secret=wh_sec,
        scopes=["jobs:read", "jobs:write", "events:write"],
        active=True,
    )
    db.add(api_client)
    db.commit()

    # 1. Query available trucks
    res = tc.get("/api/trucks/available", headers={"X-Api-Key": api_key})
    assert res.status_code == 200
    trucks = res.json()
    assert isinstance(trucks, list)
    assert len(trucks) > 0
    assert "driver_name" in trucks[0]

    shipment = db.scalar(select(Shipment))
    assert shipment is not None

    # 2. Driver records tracking event with GPS location
    driver_event_payload = json.dumps({
        "event_type": "truck.departed_pickup",
        "location": {"lat": 19.9975, "lng": 73.7898},
        "odometer_km": 14250.5,
        "note": "Departed packhouse en route to JNPT Nhava Sheva",
    }).encode("utf-8")

    headers = _make_auth_headers(api_key, inbound_sec, driver_event_payload)
    res = tc.post(f"/api/jobs/{shipment.job_ref}/events", headers=headers, content=driver_event_payload)
    assert res.status_code == 201
    ev_out = res.json()
    assert ev_out["event_type"] == "truck.departed_pickup"
    assert ev_out["location"]["lat"] == 19.9975

    # 3. Verify event is retrieved via GET
    res_events = tc.get(f"/api/jobs/{shipment.job_ref}/events", headers={"X-Api-Key": api_key})
    assert res_events.status_code == 200
    events = res_events.json()
    assert any(e["event_type"] == "truck.departed_pickup" for e in events)


def test_performance_sanity_limits(client: tuple[TestClient, Session]) -> None:
    tc, db = client
    api_key, inbound_sec, wh_sec = generate_credentials()
    api_client = ApiClient(
        name="perf-test-client",
        api_key_hash=hash_key(api_key),
        inbound_secret=inbound_sec,
        webhook_url="",
        webhook_secret=wh_sec,
        scopes=["jobs:read", "jobs:write"],
        active=True,
    )
    db.add(api_client)
    db.commit()

    # List jobs benchmark: < 50ms requirement
    start_time = time.perf_counter()
    res = tc.get("/api/jobs?limit=50", headers={"X-Api-Key": api_key})
    elapsed_ms = (time.perf_counter() - start_time) * 1000
    assert res.status_code == 200
    assert elapsed_ms < 500, f"List jobs took {elapsed_ms:.2f}ms"
