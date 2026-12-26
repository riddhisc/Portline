# Portline — Road Logistics & Fleet Execution Engine

Portline is a modern road logistics and container tracking platform designed for Indian transport corridors. It manages road haulage, truck and driver assignment, container gate-in at major ports (JNPT, Mundra, Chennai, Kolkata, Delhi ICD), Lorry Receipts (LR), distance-based E-Way Bills, and Proof of Delivery (POD).

Portline is the foundational road-leg provider for **Fortline** (ocean, customs, documents, and multimodal exception desk).

---

<!-- overview -->
![How Portline works: job steps on the road leg, the transactional outbox, and signed events to Fortline](docs/images/portline-overview.svg)

## Try it live

| | |
| --- | --- |
| Web app (original site) | https://portline-web.onrender.com |
| API health check | https://portline-api.onrender.com/health |
| Read-only login | `viewer@portline.demo` / `ViewerDemo!2026` |

> The demo runs on free hosting, so the first request after a quiet period can take about a minute while the service wakes up. All data is synthetic. The hosted admin and ops passwords are private; the Admin and Ops accounts listed in the local setup below exist only on a local Docker install.

> **Web client status.** Portline has two web clients in this repository. `apps/web` is the original plain JavaScript site and is still the one served by `portline-web`. `apps/web-next` is its replacement, built with Next.js, React, TypeScript and Tailwind. It has every feature of the old site, passes its own unit and browser tests against a local API, and is documented in [`apps/web-next/DEPLOY.md`](apps/web-next/DEPLOY.md). It has not been deployed on Render or checked against the hosted API or real phones yet, so the old site stays live until that checklist passes.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [UI design: colours, layout and usability](docs/UI_DESIGN.md)
- [Fortline integration guide](docs/fortline-integration.md)
- [Go-live guide (Render + Neon)](docs/GO_LIVE.md)
- [New web app: README and deployment guide](apps/web-next/DEPLOY.md)
- [ADR 0007: moving the web client to Next.js](docs/adr/0007-web-client-nextjs.md)
- [Rate limiting](docs/rate-limiting.md)

## Architecture & System Boundary

```mermaid
flowchart LR
    subgraph Portline ["Portline (This System)"]
        API["FastAPI Backend (8001)"]
        WEB["Web UI: Next.js (apps/web-next); original JS site (apps/web, 8080) still live"]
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

    OUTBOX -->|"1. Road events (signed)"| F_API
    F_API -->|"2. Ocean and customs events (signed)"| API
```

Road events sent to Fortline: `job.created`, `truck.assigned`, `truck.departed_pickup`, `container.gated_in_port`, `road_leg.delayed`, `truck.arrived_consignee`, `delivery.completed`, `pod.uploaded`, `truck.compliance_issue`.

Events received from Fortline: `shipment.customs_cleared`, `container.released`, `shipment.held`, `vessel.departed`, `cutoff.at_risk`, `free_days.running_out`, `exception.opened`, `exception.resolved`, `document.approved`. Pickup requests also arrive from Fortline.


### Responsibility Split
- **Portline owns**: Road leg, trucks, driver mobile mode, live milestones, physical POD uploads, and local transport compliance (LR, GSTIN, E-Way Bill).
- **Fortline owns**: Ocean vessel tracking, customs clearance, multimodal exception management, document review, and AI assistants.

---

<!-- integration-updates:start -->
## Working with Fortline

- **Road events reach Fortline.** When a driver or dispatcher records `road_leg.delayed`, `truck.arrived_consignee` or `truck.compliance_issue` on a job (`POST /api/jobs/{job_ref}/events`), Portline writes a history line and queues the event for Fortline. Fields the contract requires are filled in from the driver's note when they are missing, so a bare note is still a valid event.
- **Fortline events show up in the shipment history.** `exception.opened`, `exception.resolved`, `document.approved`, `cutoff.at_risk`, `free_days.running_out` and `vessel.departed` are recorded on the shipment as history lines instead of being dropped. `container.released`, `shipment.held` and `shipment.customs_cleared` still change the shipment as before.
- **Pickup requests from Fortline.** Fortline can create a pickup request with `POST /api/pickup-requests`; it appears in Portline's pickup list and the retry key keeps a double click from creating two.
- **Signed requests (v2).** Outbound webhooks and inbound calls carry `X-Signature: t=<unix>,v1=<hex>,v2=<hex>`. `v2` also covers the HTTP method and the path plus query, so a captured request cannot be replayed on another endpoint. Both versions are accepted, so the services can be upgraded in any order; set `HMAC_REQUIRE_V2=true` on both once they are deployed to reject v1-only requests.
- **Cold starts.** Webhook delivery waits for a sleeping Fortline to wake (up to 75 seconds per call) and stops a batch after the first transient failure, so one sleeping receiver does not use up every event's attempts. Events retry up to `OUTBOX_MAX_ATTEMPTS` (default 10) times.
<!-- integration-updates:end -->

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
- Web UI (original site, from Docker): [http://localhost:8080](http://localhost:8080)
- API Docs: [http://localhost:8001/docs](http://localhost:8001/docs)
- Health Check: [http://localhost:8001/health](http://localhost:8001/health)

### 1b. Run the new web app (optional)
```bash
cd apps/web-next
npm ci
npm run dev          # http://localhost:3000, demo mode (data stays in your browser)
```
To use it with a local API, set `API_URL` in `apps/web-next/public/config.js` (for example `http://localhost:8001`) and add `http://localhost:3000` to the API's `CORS_ORIGINS`. Leave `API_URL` empty for demo mode.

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

# Original site: legacy and UI smoke suites
node legacy/tests/run.js

# New web app: typecheck, unit tests and production build
cd apps/web-next && npx tsc --noEmit && npm test && npm run build
```

---

## API & Integration Contract
- **Contract Schema**: `contracts/openapi.json`
- **Postman / Bruno Collection**: `docs/api-collection/portline_postman_collection.json`
- **Field Guide**: Browse `docs/field-guide/` or view in-app via the `#guide` navigation link.
