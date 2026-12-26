# Portline Release Readiness Audit

> **Historical record.** This was written when the plain JavaScript site in `apps/web` was the only web client. Portline now also has `apps/web-next` (Next.js, React, TypeScript), which has not been deployed yet. See the status note in the [README](README.md) and [ADR 0007](docs/adr/0007-web-client-nextjs.md). The text below is kept as it was and is not updated.

Audit date: 2026-12-14 (Asia/Calcutta)

## Executive summary

Portline is a coherent FastAPI + PostgreSQL backend with a vanilla web client, signed Fortline/Maritera integration boundaries, transactional outbox delivery, role-aware API access, fleet assignment, driver tracking events, document/POD upload flows, and the approved Geometric Flow branding.

The repository is not production-ready yet. The current automated suite passes, but production deployment would still have material risks around durable document storage, restart-safe/distributed idempotency, driver-to-job authorization, vehicle compatibility/concurrency enforcement, and unverified external integration. These are release blockers for a real logistics operation.

No changes were made to the external Maritera/Fortline repository or service.

## Architecture and ownership

- Portline owns the road leg: jobs, shipments, trucks, drivers, milestones, tracking events, POD metadata/files, and local compliance data that is currently modeled.
- Maritera/Fortline owns ocean/customs/document orchestration and receives Portline outbound events through the versioned signed webhook contract.
- The active frontend is the static vanilla client in `apps/web/index.html`; the API is FastAPI under `apps/api/app`.
- PostgreSQL is the intended production database. Alembic migrations are the schema authority.
- Outbound integration uses the transactional outbox and HMAC v1/v2 verification. Inbound event handling is idempotent by database key.

## Branding and UI

Status: PASS for repository implementation.

- Approved Geometric Flow logo, mark, favicon, PWA icons, manifest, and brand palette are present under `apps/web/assets/brand/`.
- The browser title, metadata, favicon links, light theme defaults, navigation, hero, responsive layouts, status treatments, forms, tables, and empty/loading states use the Portline system.
- The original application workflows and static-client behavior were preserved.
- Brand implementation notes are in `BRAND_GUIDELINES.md`.

## Functional coverage

Implemented and covered by code/tests:

- Authentication, refresh tokens, role-scoped access, rate limiting, audit logging, and inactive-user checks.
- Job creation, listing, detail, legs, tracking events, pickup requests, and idempotency handling.
- Shipment lifecycle, assignment/release, maintenance, fleet dashboard, POD/document metadata, and local-disk upload flow.
- ISO 6346 container validation and normalization. Container numbers are now persisted on shipments through migration `0004_container_no`.
- Delivery-completed tracking events now release the assigned truck, matching the shipment-panel completion behavior.
- HMAC v1/v2 signature validation, timestamp checks, inbound dedupe, outbox creation, and webhook delivery logic.

## Release blockers and residual risks

### Critical — durable document storage is not configured

Documents are stored on local disk. The local Compose volume is useful for development, but the current Render-style deployment configuration does not provision a durable disk or object storage. A restart/redeploy can lose uploaded PODs and documents.

Required action: configure production object storage or a verified persistent disk, migrate/restore existing files if any, and test upload, download, restart, and backup/restore behavior.

### High — idempotency is not restart-safe or multi-instance safe

Several job/assignment/pickup paths use an in-memory idempotency store. It disappears on restart and is not shared between API replicas. Tracking-event dedupe is database-backed, but the broader command surface is not.

Required action: move command idempotency records to PostgreSQL with a unique key/body hash/result reference, or use a shared cache with durable semantics, then test retries across restarts and replicas.

### High — driver authorization is not assignment-scoped

Driver JWTs can write events, but the data model does not link a user to a driver identity and the event path does not prove that the actor is assigned to the job being updated. A valid driver token could therefore update another job unless an upstream control prevents it.

Required action: define the driver-user relationship and enforce assigned-job authorization server-side. Do not rely on the UI driver mode for this control.

### High — fleet compatibility and concurrency rules are incomplete

Assignment checks availability/maintenance state but does not fully enforce truck type, capacity, or region compatibility. Assignment also lacks a database-level lock/constraint guaranteeing one active assignment during concurrent requests.

Required action: define the authoritative compatibility matrix, enforce it in the service, add row locking or a database constraint, and test concurrent assignment attempts.

### High — Maritera/Fortline integration is not externally verified

Repository tests cover signing, payloads, outbox behavior, and mocked client behavior. No real partner endpoint, credentials, production webhook key, or end-to-end partner acknowledgement was available for this audit.

Required action: run the partner staging workflow with Maritera/Fortline owners: create job, receive job, assign truck, send departure/gate-in/delivery/POD events, verify dedupe/replay rejection, inspect outbox retry/dead-letter behavior, and confirm both sides agree on HMAC v2 activation.

### High — compliance fields are not fully modeled

GSTIN, vehicle registration, and E-Way Bill requirements are described by the product brief/validators but are not currently complete persisted fields in the active shipment/fleet schema and workflows. Validators alone do not create operational compliance records.

Required action: agree field ownership, retention, validation rules, UI placement, API contract, migration, audit behavior, and reporting requirements before claiming compliance readiness.

### Medium — HMAC v2 is not enabled by default in deployment configuration

The code supports v2 and can require it with `HMAC_REQUIRE_V2=true`, but deployment configuration does not establish that both Portline and Maritera/Fortline have switched successfully.

Required action: coordinate the key/algorithm cutover, verify clock synchronization and replay behavior, then enable v2-only enforcement.

### Medium — production seed/secret posture needs an explicit deployment gate

The image supports `SKIP_SEED=true`, but deployment must explicitly set it or provide strong one-time seed passwords. JWT, API, webhook, and database secrets must come from the deployment secret store, not defaults or examples.

Required action: set production secrets, disable demo seeding, rotate any development credentials, and verify logs do not expose credentials or signed payload secrets.

### Medium — upload validation is header-based

The upload path validates declared content type, size, and file signatures but does not perform full parsing/antivirus scanning. This is acceptable for a controlled pilot only if the storage boundary is trusted.

Required action: add malware scanning and, where required, parser-based validation before public production use.

## Database and migrations

- Alembic is the migration authority and the new container-number migration is included.
- PostgreSQL-backed tests run successfully against an isolated Compose database.
- `0004_container_no` adds a non-null, default-empty `shipments.container_no` column so existing records migrate safely.
- Before deployment, run migrations as a release step and verify a backup plus rollback procedure. Do not use `create_all()` as a production migration mechanism.

## Verification performed

Passed:

- `ruff check app tests` — passed.
- `python -m compileall -q app` — passed.
- `docker compose -p portline-audit run --build --rm -w /app api python -m pytest -q` — passed against isolated PostgreSQL; only the suite’s expected skips remained, with deprecation/cache-permission warnings.
- `node legacy/tests/run.js` — passed, 208 checks across 11 suites.
- `node --check apps/web/data-adapter.js` — passed.
- `node --check apps/web/voice-core.js` — passed.
- Inline scripts in `apps/web/index.html` — 21 scripts parsed successfully.
- Manifest/icon path validation — passed.
- `docker build -f apps/web/Dockerfile -t portline-web-brand-check .` — passed.
- `git diff --check` — passed.

Environment-blocked or incomplete:

- Host `python -m pytest` and host `python -m mypy app` could not start because the host Application Control policy blocked SQLAlchemy/mypy native DLLs. Containerized pytest is the authoritative backend result above.
- `python scripts/lint_web_scripts.py` could not complete because it invokes `npx --yes eslint@8` and the required package was unavailable in the environment.
- Real Maritera/Fortline staging/production integration was not run because partner credentials/endpoints were not supplied.
- Browser-based visual and responsive review was not treated as a substitute for the automated client checks; perform it against the deployed URL before release.

## Deployment checklist

Before a public deployment:

1. Provision PostgreSQL backups, monitoring, migrations, and restore verification.
2. Provision durable object storage or a persistent disk for documents/PODs.
3. Set strong secret-store values for JWT, database, inbound API, outbound webhook, and seed credentials; set `SKIP_SEED=true`.
4. Configure exact CORS origins, HTTPS, trusted proxy behavior, log redaction, and alerting.
5. Replace in-memory command idempotency with shared durable storage.
6. Complete driver-user authorization and fleet compatibility/concurrency enforcement.
7. Model and migrate the required GSTIN, registration, and E-Way Bill records.
8. Run the partner staging workflow and coordinate HMAC v2 enforcement.
9. Test document upload/download after restart and exercise backup/restore.
10. Verify health checks, outbox retries, dead-letter handling, rate limits, and rollback.

## Simulated or non-production features

The repository intentionally contains simulation/demo behavior for customs/clearance, FASTag/toll, vessel/ocean milestones, seeded demo data, and mocked/fixture integration tests. These are useful for demos and development but are not evidence of live provider connectivity or regulatory automation.

## Recommendation

Do not approve a production launch yet. Approve a controlled internal/staging deployment after the passing test results, but block public production until the Critical/High items above have owners, implementation or infrastructure evidence, and an end-to-end partner sign-off.

## Final blocker-resolution phase update

The follow-up phase added an S3-compatible private object-storage backend selected by environment configuration, server-side encryption for uploaded objects, compensation cleanup when database persistence fails, and Render configuration placeholders. It also added a persisted `drivers.user_id` relationship and server-side driver checks for job detail/legs/events and document list/download/upload access.

These changes reduce the storage and IDOR risks, but do not by themselves prove a configured production bucket, malware scanning, database-backed command idempotency, complete fleet compatibility/concurrency enforcement, compliance-field persistence, or real Maritera staging interoperability. Those items remain blocked or partial pending the evidence described in `PORTLINE_FINAL_BLOCKER_RESOLUTION.md`.

## Current continuation-phase status

- Implemented and tested: PostgreSQL-backed command idempotency records with unique keys, request hashes, completed-response replay, in-progress conflict handling, migration `0006_command_idempotency`, and PostgreSQL row locking for truck/shipment assignment decisions.
- Implemented and tested: persisted GSTIN, vehicle registration, E-Way Bill number/generated-at fields, API normalization/validation, audit-history participation through shipment/truck update services, and migration `0007_compliance_fields`. Validation is local format/checksum validation only.
- Implemented but externally unverified: S3-compatible private storage, driver identity linkage/authorization, HMAC v2 support, and production deployment settings.
- Requires an infrastructure/domain decision: truck capacity units, vehicle-type compatibility matrix, region/route compatibility, malware scanning, S3 IAM/backup/restore, and command idempotency retention/cleanup policy.
- Requires Maritera coordination: HMAC v2-only cutover and the real lifecycle/availability/retry/replay integration test.
- Still incomplete: active frontend shipment/fleet forms do not yet expose all newly persisted compliance fields; real government verification is not implemented; no real S3 bucket or partner environment was available for this run.

### Exact HMAC v2 cutover

1. Agree the shared webhook secret, canonical HTTP method, path/query, timestamp tolerance, and UTC clock synchronization with Maritera/Fortline.
2. Deploy both sides so outbound requests include `X-Signature: t=<unix>,v1=<hex>,v2=<hex>` and both receivers accept v2.
3. Run a staging request and verify v2 against the exact path and raw bytes; verify invalid, expired, missing-v2, and replayed requests fail.
4. Set `HMAC_REQUIRE_V2=true` on Portline only after partner staging acknowledgement, then coordinate the same enforcement on the partner side.
5. Rotate/retire the old secret only after the agreed rollback window and confirm outbox retries remain verifiable.

### Production controls checklist

- `SKIP_SEED=true` is configured in `render.yaml`; production must still verify no demo users/passwords are seeded.
- `CORS_ORIGINS` must contain only the exact HTTPS frontend origin(s), with no wildcard and no local origins.
- HTTPS must terminate at the platform edge; the application must run behind the platform’s trusted proxy configuration, with forwarded headers accepted only from the platform boundary.
- JWT, database, inbound API, webhook, S3, and seed secrets must be secret-store values; rotate development credentials and redact authorization, signatures, document names, and personal data from logs.
- PostgreSQL backups, point-in-time recovery, migration rollback, S3 versioning/retention, and restore drills require deployment-owner evidence.
