# Portline final functional audit

Scope: functionality, backend, database, security and reliability. Logo, favicon, icons, CSS, colours, typography and layout were not changed. The only UI edits are form fields and messages (see section 2).

**Recommendation: NO-GO for real customer data today.** The code-level gaps listed in the brief are largely closed and tested, but several items need infrastructure or credentials that were not available. They are listed under "Not done / blocked". Nothing below claims a live integration worked.

## 1. Fleet assignment
Implemented (`app/services/fleet.py`, `fleet_rules.py`, migration `0008_assignment_history`):
- Lock order is always shipment then truck (`SELECT ... FOR UPDATE`), so concurrent assignments serialise on PostgreSQL. SQLite (dev/tests only) uses an in-process lock.
- Blocks: truck in maintenance (status or an in-progress maintenance record), truck already assigned (needs explicit `force` = reassign), truck marked in use, a stale second shipment still pointing at the truck, a driver login linked to more than one truck, delivered shipments.
- `assignment_history` table records every assigned / reassigned / released action with truck, driver name, reason and actor. Assign, reassign, replace, manual release, delivery and shipment deletion all write to it.
- Trucks are released on delivery and on shipment deletion. **There is no "Cancelled" shipment status in the domain**, so release-on-cancellation cannot exist until one is defined (decision D4).
- Capacity unit is defined: truck `cap` is tonnes ("28 t"), shipment `weight` is kilograms. Parsing is in `fleet_rules.py`.
- Compatibility checks are **on by default** following the owner's decisions of 2026-12-17: (D1) truck category must equal the shipment's requested vehicle type; (D2) truck region must equal the shipment's region, and an operator may override this with `force`; (D3) load must not exceed capacity (truck tonnes vs shipment kg, no safety margin). Type and capacity cannot be overridden by `force`. Shipments with no vehicle type or weight skip those checks; an unreadable capacity or weight is rejected. Switches: `FLEET_ENFORCE_TRUCK_TYPE`, `_REGION`, `_CAPACITY`. Consequence to expect: demo trucks will no longer be assignable to shipments of a different vehicle type. The web panel already sorts matching trucks first.
- Route compatibility (road-leg distance, corridor) is **not implemented**; there is no rule source.
- Tests: `tests/test_fleet_rules.py` (history, maintenance, delivery release, optional rules, 4-way concurrent race with exactly one winner). The race test passes on SQLite and on PostgreSQL 16.

## 2. Transport compliance
- Validators already existed and were already enforced by the API schemas: ISO 6346 container check digit, GSTIN modulo-36, standard and BH-series vehicle registrations, 12-digit E-Way Bill, validity at 200 km/day (`calculate_eway_validity`). Fields persist (migration 0007) and edits keep the old and new value in the shipment history and the audit log.
- New: the shipment edit panel now has container number, GSTIN, E-Way Bill number and generated-date fields; the truck edit form has a registration field. Both validate in the browser (`window.PLValidate` in `data-adapter.js`, mirroring the API) and the API repeats every check. Wording says "format check only, not verified with GST / E-Way Bill / VAHAN".
- **No government verification exists.** Nothing calls the GST portal, NIC E-Way Bill or VAHAN. E-Way Bill expiry is calculated, not looked up, and the 200 km/day figure is the standard-cargo default; over-dimensional cargo differs. The BH-series pattern should be checked against the current MoRTH notification.
- Gap: the "Add trucks" dialog creates trucks locally from photo/3D files and does not call `POST /trucks` in API mode, so a registration cannot be entered at creation there (it can be saved right after via edit). Also, no shipment-create form exists in the web app beyond bulk import. Both are pre-existing; wiring them is a UI-flow change I did not make.
- Tests: `tests/test_compliance_and_documents.py`.

## 3. Driver authorisation
- Drivers now only see their own shipment(s) and truck in `GET /shipments`, `GET /shipments/{ref}` (another driver's job returns 404, same as a missing one) and `GET /trucks`. Before this change a driver could list and read every shipment and truck. That was a real IDOR and is fixed.
- Documents: list, upload and download are limited to the assigned driver; delete is admin/ops only; downloads of documents whose shipment is missing are denied to drivers.
- Job events/legs/milestones already enforced assignment (`require_assigned_driver`).
- Provisioning: `POST /trucks/{id}/driver/account` (admin only) creates a `driver` user, links it, returns a one-time temporary password (not stored in clear or audited). Linking via `PUT /trucks/{id}/driver` now requires an active driver-role account that is not linked elsewhere.
- Existing driver records: no data migration was needed (`drivers.user_id` is nullable and unique from 0005); existing drivers without a login simply have none until an admin provisions one. This was reasoned from the schema, not run against production data.
- Tests: `tests/test_driver_authorization.py`.

## 4. Documents and POD
- Existing and verified by tests: extension allow-list, magic-byte check, 10 MB limit, empty file, path stripped from filenames, private authenticated download, S3 backend with `AES256` server-side encryption, local path confinement.
- New: `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store` on downloads; ASCII-safe filename header; database record is deleted before the object (a failed commit no longer loses the file); optional ClamAV scan (`CLAMAV_HOST`, `CLAMAV_PORT`, `MALWARE_SCAN_REQUIRED`, fail-closed when required).
- The ClamAV client is tested with a fake socket only. **It has never run against a real clamd.**
- **Not done:** real S3 upload/download/restart/restore test (no credentials or network); bucket versioning, retention, lifecycle and backup configuration are infrastructure settings that must be applied in the storage provider, see section 8.

## 5. Idempotency and events
- `check_and_store_idempotency` now commits the idempotency row and the command's writes in one transaction. A crash leaves neither, so a retry re-runs; a committed command always has its stored response. Concurrent duplicates wait on the unique key on PostgreSQL. A same-key request with a different body, or on a different endpoint, returns 409 `idempotency_conflict`. A failed command does not consume the key. Legacy `in_progress` rows are taken over after `IDEMPOTENCY_STALE_SECONDS` (default 300).
- Covered: job creation, pickup request, job truck assignment, tracking events (departure, gate-in, delay, delivery completion, POD), and now truck assign/release, shipment assign/release and status change (optional `Idempotency-Key`).
- Not covered: shipment create/update/note/bulk import and document upload have no idempotency key support (decision D5: do they need one?). Tracking events also dedupe on their own `idempotency_key`.
- Outbox retry/backoff/dead-letter and the HMAC v2 tests already existed (`test_outbox_worker.py`, `test_hmac_v2.py`) and still pass; I did not extend them. The outbox worker runs inside the API process, so it stops when the API sleeps (Render free tier).
- Tests: `tests/test_command_endpoints_idempotency.py`.

## 6. Maritera integration
Contract and signature behaviour is covered by the existing automated tests (HMAC v2, timestamp window, replay, duplicate events, invalid signature, outbox retry). **BLOCKED: a real credentialed staging lifecycle test** (Portline staging + Maritera staging with shared secrets) was not performed and cannot be done from this sandbox. Until it is, the integration must be treated as unproven end to end.

## 7. Driver mobile
**Not verified.** I did not run a mobile-device or mobile-viewport test of login, GPS permission handling, poor-network retries or POD capture in this task. Existing legacy tests cover the driver page logic only. Needs a manual or automated pass on real phones.

## 8. Security and deployment
- New production gate: with `APP_ENV=production` the API refuses to start if the JWT secret is the default or under 32 characters, demo login is on, storage is not S3, the database is SQLite, rate limiting is off, or CORS lists localhost (`tests/test_production_gate.py`). Default (`development`) is unchanged, so current Render deploys are unaffected. Set `APP_ENV=production` only when ready for real data.
- Existing: JWT access/refresh, password hashing, role checks, per-user and per-IP rate limits, `/health`, `/ready` (checks migrations), CORS allow-list.
- Not audited in depth: trusted-proxy handling beyond the existing header rule; HMAC secrets are stored in clear text in `api_clients` (needed to sign; encrypt at rest with a KMS or column encryption before production); logs were not exhaustively scanned for secrets.
- Backup/restore: not configured and not tested. Required: managed PostgreSQL with point-in-time recovery and a rehearsed restore; S3 bucket versioning, SSE, lifecycle/retention and cross-region or cross-account copy.

## 9. Test results (this sandbox, 2026-12-17)
| Check | Result |
|---|---|
| Backend pytest, SQLite | 184 passed, 1 skipped |
| Backend pytest, fresh PostgreSQL 16.15 | 185 passed (includes the 4-way concurrent assignment test and migration up/down/up) |
| Alembic upgrade head, downgrade to 0002, upgrade again (PG) | passed (`test_migrations.py` updated: it still assumed head was 0003) |
| ruff, mypy (36 files) | clean |
| OpenAPI contract | regenerated, `--check` fresh, changelog updated |
| Legacy UI suite | 208 checks, all passing |
| Inline script lint | OK |
| Browser check of new compliance fields (Chromium) | validators correct; invalid GSTIN blocked with message; valid values saved and upper-cased; no page errors |
| TypeScript / production build | **not applicable to Portline** (plain JS web app); Maritera's frontend was not touched |
| Docker build | **NOT RUN**: Docker CLI present but no daemon in the sandbox |
| Real S3, real ClamAV, real Maritera staging, mobile devices | **NOT RUN** |

Note: `alembic/env.py` now calls `fileConfig(..., disable_existing_loggers=False)`; without it the migration test silenced app loggers and made a log-capture test fail only in the PostgreSQL run.

## 10. Decisions required from the business
- D1-D3 **decided** (strict type match; region match with force override; strict capacity, tonnes/kg, no margin). Still open: whether any truck category can carry another's cargo (a compatibility matrix instead of equality), and whether one truck may carry several shipments (not supported today).
- D4 Is there a Cancelled status, and what should it do to the truck and the Maritera event stream?
- D5 Which remaining commands need idempotency keys (shipment create, bulk import, uploads)?
- D6 Should drivers be allowed to change milestones themselves in the web UI, and which ones?
- D7 Retention period for documents and audit logs, and malware-scan policy (required or best effort).

## 11. Unresolved issues
- Production GO requires: real S3 with versioning/retention/backup proven by a restore; a managed PostgreSQL backup and restore rehearsal; a real Maritera staging lifecycle test; mobile driver testing; Docker build; HMAC secrets encrypted at rest; `APP_ENV=production` with demo login off; decisions D1-D7.
- Outbox worker inside the API process is not durable when the host sleeps; use a separate worker service.
