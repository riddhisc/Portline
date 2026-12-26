CURRENT_PHASE: P6 (COMPLETE)

> **Historical record.** This was written when the plain JavaScript site in `apps/web` was the only web client. Portline now also has `apps/web-next` (Next.js, React, TypeScript), which has not been deployed yet. See the status note in the [README](../README.md) and [ADR 0007](adr/0007-web-client-nextjs.md). The text below is kept as it was and is not updated.

## Done
- **Phase 0 (Audit & Freeze):**
  - Initialized Git repo, added `.gitignore` and `.cursor/rules/phase-lock.mdc`.
  - Created target monorepo layout (`apps/web`, `apps/api`, `packages/api-types`, `legacy`, `data/synthetic`, `docs/adr`, `docs/field-guide`, `docs/screenshots`).
  - Preserved original app (`index.html`, `tests/`, `package.json`, `README.md`, `docs/screenshots/`) unchanged in `legacy/` and tagged `v0-legacy`.
  - Wrote [docs/module-map.md](docs/module-map.md) and [docs/legacy-behaviour.md](docs/legacy-behaviour.md).
  - Wrote [docs/adr/0001-strangler-migration.md](docs/adr/0001-strangler-migration.md).
  - Verified legacy test suite: 121 checks across 9 suites all passing.

- **Phase 1 (Postgres & FastAPI Backend Core):**
  - FastAPI app with SQLAlchemy 2.0, Alembic, PostgreSQL 16, and argon2-cffi.
  - Core models for users, customers, trucks, drivers, maintenance, shipments, documents, and audit logging.
  - Strangler pattern adapter (`data-adapter.js`) connecting frontend seamlessly to backend.
  - Written ADRs: `0002-notes-history-storage.md`, `0003-cache-write-through.md`, `0004-auth-token-approach.md`.

- **Fortline Integration & Road Logistics Core API:**
  - Contracts committed at `contracts/openapi.json` and 18 event schemas.
  - Signed HMAC-SHA256 authentication and scope verification.
  - Transactional Outbox pattern with retry backoff and dead-letter queue.
  - Driver mode with live milestone events and proof of delivery uploads.

- **Portline Finishing Pass (Complete):**
  - **Part 1 (Driver Mode & GPS Provenance)**:
    - Removed all fake/simulated coordinate fallbacks across frontend and API.
    - Milestone logging accepts `location: null` and displays "Location off" when location permission is unavailable or denied.
  - **Part 2 (Outbox Admin & Reliability)**:
    - Built Admin Outbox Manager (`#outbox`) to inspect, replay dead letters, and trigger batch dispatch.
    - Created Postman/Bruno collection in `docs/api-collection/`.
    - Implemented India logistics domain validators (ISO 6346 check digit, vehicle registration standard/BH regex, GSTIN Modulo 36 checksum, and distance-based E-Way bill validity) in `app/services/rules.py`.
    - Added tests for transaction failure rollback, out-of-order event ordering by `occurred_at`, and audit logging on writes.
  - **Part 3 (Product Pages & Experience)**:
    - Authored 8 chapters in `docs/field-guide/` and created in-app Field Guide viewer (`#guide`).
    - Built real Database-Computed Impact Page (`#impact`) with true on-time delivery and fleet utilization rates.
    - Added 8-step interactive guided tour and Admin-only "Load demo scenario" button.
  - **Part 4 (Shipment & CI/CD)**:
    - Multi-stage non-root Dockerfiles with healthchecks for `apps/api` and `apps/web`.
    - GitHub Actions CI workflow in `.github/workflows/ci.yml`.
    - Free-tier deployment guide with cold-start resiliency in `docs/deployment.md`.
    - Comprehensive root `README.md` with system boundary diagrams and demo credentials.

- **Verification Pass (Complete):**
  - **Contract Safety**: Confirmed 0 diff against pre-finishing baseline commit `1726b70` (`git diff --stat 1726b70 -- contracts/`). OpenAPI schema and event definitions remain 100% frozen and intact.
  - **Code Quality**: Ruff check clean, Mypy type-check 100% clean (0 errors across 32 source files).
  - **Docker Hardening**: Multi-stage non-root containers verified healthy (`portline-api-1`, unprivileged non-root nginx on port 8080 `portline-web-1`, `portline-postgres-1`).
  - **Table-Driven Domain Validators**: 52 test vectors in `tests/test_validators.py` testing ISO 6346 (CSQU3054383), GSTIN Modulo 36 checksum, Indian vehicle registrations (Standard and BH series), 12-digit E-Way bills, and distance-based statutory validity boundaries (200 km intervals).
  - **UI Smoke Tests**: 17 checks in `legacy/tests/ui-smoke.test.js` verifying Outbox manager (list, filter, replay), Impact page (DB metrics calculation), Field Guide (all 8 chapters load, Mermaid block renders), Driver mode (location denied shows "Location off" and null location coordinates), and 8-step Guided Tour.
  - **Demo Scenario Service Layer & Idempotency**: `tests/test_demo_scenario.py` verifying `seed_sahyadri_jobs` executes via service layer generating jobs, tracking events, outbox rows, and audit logs, and guarantees idempotency on duplicate runs.
  - **Factual Accuracy Audit**: Verified `docs/field-guide/*.md` and `docs/deployment.md`. Explicitly declared in `real-vs-simulated.md` that the Fortline link is a real API and only customs, FASTag and vessel positions are simulated.

## Verification Checklist
- [x] Contract safety: 0 diff against pre-finishing pass commit
- [x] Code quality: Ruff check clean, Mypy clean (0 errors in 32 files)
- [x] Docker: All containers healthy (non-root API UID 1001 and non-root Nginx on 8080)
- [x] Table-driven domain validator tests: 52 vectors passing in `tests/test_validators.py`
- [x] UI smoke tests: 17 checks passing in `legacy/tests/ui-smoke.test.js`
- [x] Demo scenario idempotency: `tests/test_demo_scenario.py` passing
- [x] Full backend test suite: 74/74 pytest checks passing
- [x] Full web/legacy test suite: 138/138 checks passing across 10 suites
- [x] No fake GPS coordinates anywhere in the codebase
- [x] Honest real vs simulated disclosure documented in `real-vs-simulated.md`

## How to Run
- Start services: `docker compose up -d`
- Run migrations: `docker compose exec api alembic upgrade head`
- Run seed: `docker compose exec api python -m app.seed --scenario sahyadri-jobs`
- Run backend tests: `docker compose exec api pytest -v`
- Run legacy tests: `node legacy/tests/run.js`
- Web UI: Open `http://localhost:8080/` (Sign in with `ops@portline.demo` / `OpsDemo!2026`, admin credentials `admin@portline.demo` / `AdminDemo!2026`, or driver mode at `#driver`).

- **Post-review fixes (2026-11-27):** see [CHANGES.md](../CHANGES.md) and [ADR 0006](adr/0006-webhook-api-key-and-outbox-worker.md).
  - Per-client `webhook_api_key` replaces the hardcoded `outbound` header; missing key = refuse and keep the event.
  - Automatic outbox worker (`OUTBOX_WORKER_ENABLED`), no silent drop when there is no subscriber.
  - Fresh-database bug fixed: seeded jobs now use the same `job_ref` generator as the API.
  - Backend tests verified on **PostgreSQL 16** (93 passed incl. migration test) and SQLite (92 passed, 1 skipped).
  - BH registration rule corrected (exactly two series letters, no I or O).
