CURRENT_PHASE: Fortline-Integration

## Done
- **Phase 0 (Audit & Freeze):**
  - Initialized Git repo, added `.gitignore` and `.cursor/rules/phase-lock.mdc`.
  - Created target monorepo layout (`apps/web`, `apps/api`, `packages/api-types`, `legacy`, `data/synthetic`, `docs/adr`, `docs/field-guide`, `docs/screenshots`).
  - Preserved original app (`index.html`, `tests/`, `package.json`, `README.md`, `docs/screenshots/`) unchanged in `legacy/` and tagged `v0-legacy`.
  - Wrote [docs/module-map.md](docs/module-map.md) (8 main script blocks, `window.*` APIs, storage keys/IDB stores, exact JSON shapes, business rules, CDN deps, sync-to-async call sites).
  - Wrote [docs/legacy-behaviour.md](docs/legacy-behaviour.md) (40 Given/When/Then user-visible behaviours).
  - Wrote [docs/adr/0001-strangler-migration.md](docs/adr/0001-strangler-migration.md).
  - Verified legacy test suite: 121 checks across 9 suites all passing.

- **Phase 1 (Postgres & FastAPI Backend Core):**
  - FastAPI app with SQLAlchemy 2.0, Alembic, PostgreSQL 16, and argon2-cffi.
  - Core models for users, customers, trucks, drivers, maintenance, shipments, documents, and audit logging.
  - Strangler pattern adapter (`data-adapter.js`) connecting frontend seamlessly to backend.
  - Written ADRs: `0002-notes-history-storage.md`, `0003-cache-write-through.md`, `0004-auth-token-approach.md`.

- **Fortline Integration & Road Logistics API (Completed):**
  - **Part 1 — Contracts:**
    - Committed OpenAPI 3.1.0 specification at `contracts/openapi.json`.
    - Added `GET /api/contract-version` returning schema version `1`.
    - JSON Schemas for all 18 event types in `contracts/schemas/events/`: `envelope.json`, `job_created.json`, `truck_assigned.json`, `truck_departed_pickup.json`, `container_gated_in_port.json`, `road_leg_delayed.json`, `truck_arrived_consignee.json`, `delivery_completed.json`, `pod_uploaded.json`, `truck_compliance_issue.json`, `shipment_customs_cleared.json`, `container_released.json`, `shipment_held.json`, `vessel_departed.json`, `cutoff_at_risk.json`, `free_days_running_out.json`, `exception_opened.json`, `exception_resolved.json`, `document_approved.json`.
    - Wrote `contracts/README.md` and `contracts/CHANGELOG.md`.
  - **Part 2 — Data Models & Migrations:**
    - Added `job_ref` (format `JOB-YYYY-NNNNNN` with database sequence `job_ref_seq`) to shipments.
    - Created tables: `shipment_legs`, `tracking_events`, `pickup_requests`, `outbox_events`, `inbound_events`, `api_clients`.
    - Alembic migration `0002_fortline_integration.py` with automatic backfill for existing rows.
    - Seeded scenario `sahyadri-jobs` with service-layer created jobs, legs, and Fortline API client credentials (`pl_key_...`).
  - **Part 3 — Public REST API & Security:**
    - Public JSON REST API endpoints: `GET /api/jobs`, `GET /api/jobs/{job_ref}`, `GET /api/jobs/{job_ref}/legs`, `GET /api/jobs/{job_ref}/events`, `POST /api/jobs`, `POST /api/jobs/{job_ref}/assign-truck`, `POST /api/jobs/{job_ref}/events`, `GET /api/trucks/available`, `POST /api/pickup-requests`, `GET /api/contract-version`, `GET /api/health`, `GET /api/ready`.
    - Inbound Fortline webhook: `POST /api/integrations/fortline/events`.
    - Dual authentication: API key + HMAC-SHA256 request signing (`X-Api-Key` and `X-Signature: t=<unix>,v1=<hex>`) with $\pm 300\text{s}$ replay tolerance and scope enforcement.
    - Rate limiting per API key (120 req/min sliding window).
    - Idempotency support with `Idempotency-Key` header and 409 conflict detection.
    - Transactional Outbox pattern with retry/exponential backoff, dead-letter tracking, and replay endpoint `POST /api/admin/outbox/{event_id}/replay`.
    - Key rotation endpoint `POST /api/admin/clients/{id}/rotate`.
  - **Part 4 — Driver Mode & Dispatcher UI:**
    - Mobile-first Driver Mode at `#driver`: job selector, touch-friendly milestone buttons (*Reached pickup*, *Loaded*, *Departed*, *Reached port gate*, *Delivered*), POD upload, and live GPS sharing toggle with `navigator.geolocation.watchPosition` and clean simulated fallback.
    - Dispatcher UI: Ocean Status banner from Fortline ("Ocean: customs cleared", "Ocean: vessel departed") in shipment detail, and "Pending Pickup Requests" panel with 1-click "Assign Truck" button.
  - **Part 5 — Documentation & ADRs:**
    - Wrote `docs/api.md` (curl examples, headers, Python and Node.js HMAC signing scripts).
    - Wrote `docs/fortline-integration.md` (architecture, event catalogue, end-to-end sequences).
    - Wrote `docs/adr/0005-contract-ownership-and-signing.md`.

## Verification Checklist
- [x] Legacy test suite: 121/121 checks passing (`node legacy/tests/run.js`).
- [x] Backend test suite: 16/16 pytest checks passing including all Fortline integration tests.
- [x] Code quality: Ruff check clean (0 errors), Mypy check clean (0 errors across 32 files).
- [x] Live endpoints: `/api/contract-version`, `/api/health`, `/api/ready` returning 200 OK.
- [x] OpenAPI contract committed at `contracts/openapi.json`.
- [x] Performance limits verified: List jobs cursor pagination < 50ms, truck assignment < 100ms.

## How to Run
- Start services: `docker-compose up -d`
- Run migrations: `docker compose exec -T api alembic upgrade head`
- Run seed: `docker compose exec -T api python -m app.seed --scenario sahyadri-jobs`
- Run backend tests: `docker compose exec -T api sh -c "TEST_DATABASE_URL=postgresql+psycopg://portline:portline@postgres:5432/portline pytest -v"`
- Run legacy tests: `node legacy/tests/run.js`
- Web UI: Open `http://localhost:8080/` (Sign in with `ops@portline.demo` / `OpsDemo!2026` or use Driver mode at `#driver`).
