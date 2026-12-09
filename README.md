# Portline — Road Logistics & Fleet Execution Engine

Portline is a modern road logistics and container tracking platform designed for Indian transport corridors. It manages road haulage, truck and driver assignment, container gate-in at major ports (JNPT, Mundra, Chennai, Kolkata, Delhi ICD), Lorry Receipts (LR), distance-based E-Way Bills, and Proof of Delivery (POD).

Portline is the foundational road-leg provider for **Fortline** (ocean, customs, documents, and multimodal exception desk).

---

<!-- overview -->
![How Portline works: job steps on the road leg, the transactional outbox, and signed events to Fortline](docs/images/portline-overview.svg)

## Try it live

| | |
| --- | --- |
| Web app | https://portline-web.onrender.com |
| API health check | https://portline-api.onrender.com/health |
| Read-only login | `viewer@portline.demo` / `ViewerDemo!2026` |

> The demo runs on free hosting, so the first request after a quiet period can take about a minute while the service wakes up. All data is synthetic. The hosted admin and ops passwords are private; the Admin and Ops accounts listed in the local setup below exist only on a local Docker install.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [UI design: colours, layout and usability](docs/UI_DESIGN.md)
- [Go-live guide (Render + Neon)](docs/GO_LIVE.md)

## Architecture & System Boundary

```mermaid
flowchart LR
    subgraph Portline ["Portline (This System)"]
        API["FastAPI Backend (8001)"]
        WEB["Vanilla JS Web UI (8080)"]
        DB[("PostgreSQL 16")]
        OUTBOX["Transactional Outbox"]
        API --- DB
        OUTBOX --- DB
        WEB --- API
    end

    subgraph Fortline ["Fortline (Parent System)"]
        F_API["Fortline Core API (8002)"]
        F_DESK["Exception Desk & AI"]
    end

    OUTBOX -->|"Signed HMAC Webhook (job.created, truck.assigned, pod.uploaded)"| F_API
    F_API -->|"Signed Inbound Webhook (container.released, shipment.held)"| API
```

### Responsibility Split
- **Portline owns**: Road leg, trucks, driver mobile mode, live milestones, physical POD uploads, and local transport compliance (LR, GSTIN, E-Way Bill).
- **Fortline owns**: Ocean vessel tracking, customs clearance, multimodal exception management, document review, and AI assistants.

---

## Real vs. Simulated Transparency

| Component | Status | Details |
|---|---|---|
| **Portline Core API** | **REAL** | FastAPI, real relational database schemas, OpenAPI 3.1 contract. |
| **Driver Mode & Geolocation**| **REAL** | Real browser Geolocation API. If permission is off/denied, records verified milestone with `location: null` and displays "Location off". **Never invents fake coordinates.** |
| **Transactional Outbox** | **REAL** | Exponential backoff retry, replay dead-letters, atomic write with job mutations. |
| **India Domain Logic** | Implemented and unit-tested; not yet enforced on form input | ISO 6346 container check digit, GSTIN modulo 36 check digit, vehicle registration regex (standard + BH series), and distance-based E-Way bill validity. |
| **Port Customs / FASTag** | *Simulated* | ICEGATE customs clearance and highway FASTag passes are triggered synthetically or via Fortline events. |

---

## Demo Credentials & Access

| Role | Email | Password | Permissions |
|---|---|---|---|
| **Admin** | `admin@portline.demo` | `AdminDemo!2026` | Full CRUD, Outbox manager, API client rotation, Demo loader. |
| **Operations** | `ops@portline.demo` | `OpsDemo!2026` | Job dispatch, fleet allocation, maintenance logging. |
| **Viewer** | `viewer@portline.demo` | `ViewerDemo!2026` | Read-only access to shipments, fleet, and impact metrics. |

---

## Quickstart

### 1. Run with Docker Compose
```bash
docker compose up -d
```
- Web UI: [http://localhost:8080](http://localhost:8080)
- API Docs: [http://localhost:8001/docs](http://localhost:8001/docs)
- Health Check: [http://localhost:8001/health](http://localhost:8001/health)

### 2. Connect Fortline (optional)
Set the same key on both sides before starting (Fortline's name for it is `PORTLINE_INBOUND_API_KEY`):
```bash
export FORTLINE_WEBHOOK_API_KEY=<long random value>
export FORTLINE_WEBHOOK_URL=http://host.docker.internal:8002/api/integrations/portline/events
docker compose up -d
docker compose exec api python -m app.seed --scenario sahyadri-jobs   # creates the fortline client
```
On an existing database use `docker compose exec api python -m app.cli webhook-key --client fortline --key <value>`.
Details: [docs/fortline-integration.md](docs/fortline-integration.md).

## Live demo

- Web: `<PORTLINE_WEB_URL>`
- API: `<PORTLINE_API_URL>`
- API health: `<PORTLINE_API_URL>/health`

Replace these placeholders only in a private deployment note or release announcement; do not commit credentials.

### 3. Run Tests
```bash
# Python backend tests (SQLite by default; set TEST_DATABASE_URL to run them on PostgreSQL)
docker compose exec api pytest -v

# Legacy and UI smoke suites (138 checks)
node legacy/tests/run.js
```

---

## API & Integration Contract
- **Contract Schema**: `contracts/openapi.json`
- **Postman / Bruno Collection**: `docs/api-collection/portline_postman_collection.json`
- **Field Guide**: Browse `docs/field-guide/` or view in-app via the `#guide` navigation link.
