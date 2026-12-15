# Portline Public REST API Specification

**Service:** Portline Road Logistics & Fleet Platform  
**Base URL:** `http://localhost:8080/api` (via web proxy) or `http://localhost:8001/api` (direct API)  
**Contract Version:** `1.0.0` (Schema Version `1`)  
**Specification:** OpenAPI 3.1.0 available at [contracts/openapi.json](file:///contracts/openapi.json)

---

## 1. Authentication & Security Protocol

Portline supports two authentication modes:
1. **System-to-System (API Key + HMAC-SHA256 Signature):** Used by Fortline, automated scripts, and microservices.
2. **User Session (JWT Bearer Token):** Used by the Portline Web UI, Operations Dispatchers, and Mobile Driver Mode.

### 1.1 System-to-System Headers
Every mutating request (`POST`, `PUT`, `PATCH`, `DELETE`) or signed query requires two headers:
- `X-Api-Key`: The API key generated during client registration (e.g. `pl_key_...`).
- `X-Signature`: Signature envelope in format `t=<unix_timestamp_seconds>,v1=<hex_hmac_sha256>`.

#### Signature Construction
$$\text{Signature} = \text{HMAC-SHA256}(\text{client\_inbound\_secret}, \text{timestamp} + "." + \text{raw\_request\_body})$$

- For `GET` requests without body, `raw_request_body` is empty bytes `b""`.
- **Clock Skew Tolerance:** Timestamps older or newer than 300 seconds ($5$ minutes) are rejected with `401 Unauthorized` (`signature_expired`).

### 1.2 Idempotency
All mutating POST requests accept an optional `Idempotency-Key` header (UUID or unique client identifier):
- Requests submitted with an idempotency key return the stored response when repeated with the same body (409 if the body differs). **Current limitation:** the store is in process memory, so it is cleared on restart, has no expiry yet and is not shared between API replicas. Move it to a database table before scaling out.
- A replayed request with an **identical payload** immediately returns the cached response with the original status code and body.
- A replayed request with a **mismatched payload** returns `409 Conflict` (`idempotency_conflict`).

---

## 2. HMAC Signature Generation Scripts

### Python 3
```python
import hashlib
import hmac
import time
import requests

API_KEY = "pl_key_bpI-aXVGmjrr4kAcgGZM1ePVc_qk1UF1wI88kcu97ko"
INBOUND_SECRET = "pl_sec_69df1a71172b049aa50c1ae9d1862249a9da4a60eac289db"
BASE_URL = "http://localhost:8080/api"

def make_signed_request(method: str, path: str, payload_bytes: bytes = b""):
    t = int(time.time())
    sig_content = f"{t}.".encode() + payload_bytes
    v1 = hmac.new(INBOUND_SECRET.encode(), sig_content, hashlib.sha256).hexdigest()
    
    headers = {
        "X-Api-Key": API_KEY,
        "X-Signature": f"t={t},v1={v1}",
        "Content-Type": "application/json",
    }
    url = f"{BASE_URL}{path}"
    return requests.request(method, url, data=payload_bytes, headers=headers)
```

### Node.js (JavaScript / TypeScript)
```javascript
const crypto = require('crypto');

function getSignedHeaders(apiKey, secret, bodyString = '') {
  const timestamp = Math.floor(Date.now() / 1000);
  const signaturePayload = `${timestamp}.${bodyString}`;
  const hmac = crypto.createHmac('sha256', secret);
  hmac.update(signaturePayload);
  const v1 = hmac.digest('hex');

  return {
    'X-Api-Key': apiKey,
    'X-Signature': `t=${timestamp},v1=${v1}`,
    'Content-Type': 'application/json'
  };
}
```

---

## 3. Core API Endpoints

### 3.1 Service Health & Contract
- `GET /api/contract-version`  
  Returns schema version `1` and provider details.
- `GET /api/health`  
  Liveness probe returning `{"status": "ok"}`.
- `GET /api/ready`  
  Readiness probe verifying database connectivity and disk storage.

### 3.2 Road Freight Jobs (`/api/jobs`)
- `GET /api/jobs`  
  Pagination (opt-in, for partners that reconcile every change): `?sort=updated_asc&limit=<=500&cursor=<opaque>`. Rows are ordered by `(updated_at, job_ref)`; the body stays a plain list, the next page's cursor is in the `X-Next-Cursor` response header (absent on the last page) and `X-Pagination: keyset` is always sent in this mode. An invalid cursor returns 422 `invalid_cursor`. Without `sort`, the order is newest-created first and there is no cursor.  
  List jobs with cursor pagination and filtering (`status`, `kind`, `customer`, `updated_since`, `limit`). Emits `ETag` caching header.
- `POST /api/jobs`  
  Create a new transportation job with automated `job_ref` generation (`JOB-YYYY-NNNNNN`), road leg planning, and `job.created` outbox event emission.
- `GET /api/jobs/{job_ref}`  
  Retrieve complete job details by canonical job reference.
- `GET /api/jobs/{job_ref}/legs`  
  Retrieve all planned and executed journey legs for this job.
- `GET /api/jobs/{job_ref}/events`  
  Retrieve chronologically ordered tracking milestones and telemetry events.
- `POST /api/jobs/{job_ref}/assign-truck`  
  Assign an available truck and driver to the job. Enqueues `truck.assigned` outbox event.
- `POST /api/jobs/{job_ref}/events`  
  Record milestones from drivers or external partners (e.g. `truck.departed_pickup`, `container.gated_in_port`, `delivery.completed`).

### 3.3 Available Trucks (`/api/trucks/available`)
- `GET /api/trucks/available?region=Mumbai%20/%20JNPT&class=Container%20truck`  
  Query available fleet matching origin node, container type, and maintenance readiness.

### 3.4 Pickup Requests (`/api/pickup-requests`)
- `POST /api/pickup-requests`  
  Triggered when an import container is released at a terminal. Queues the request for dispatcher assignment.

### 3.5 Inbound Fortline Webhook (`/api/integrations/fortline/events`)
- `POST /api/integrations/fortline/events`  
  Accepts signed event envelopes from Fortline (`container.released`, `shipment.customs_cleared`, `shipment.held`, `vessel.departed`). Deduplicates via `event_id`.

### 3.6 Administration & Outbox (`/api/admin/*`)
- `POST /api/admin/clients` (Admin Role): Register new API clients.
- `POST /api/admin/clients/{id}/rotate` (Admin Role): Rotate API key and secrets.
- `GET /api/admin/outbox` (Admin Role): Inspect transactional outbox event delivery queue.
- `POST /api/admin/outbox/{event_id}/replay` (Admin Role): Retry dead-lettered or failed outbox events.
