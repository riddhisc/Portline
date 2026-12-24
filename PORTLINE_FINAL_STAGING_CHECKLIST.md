# Portline final staging checklist

Status labels: **RESOLVED** (implemented and verified here), **PARTIALLY RESOLVED** (implemented, but an external piece is unverified), **BLOCKED** (needs your credentials, infrastructure or a decision), **NOT STARTED**.

**Verdict: not declared production-ready.** Everything that can be built and tested locally is done. The items marked BLOCKED below are critical and need you.

## 1. Business rules

| Item | Status | Evidence / note |
|---|---|---|
| D4 Cancellation workflow | RESOLVED (Maritera sync PARTIALLY RESOLVED) | `POST /shipments/{ref}/cancel`, `POST /jobs/{ref}/cancel`. Admin/ops only, reason required (5+ chars), truck and driver released, assignment history kept, actor/time/reason stored, pickup requests cancelled, dispatch/status/events refused afterwards, repeat cancel is a no-op, cancel vs delivery race has one winner (`test_cancel_and_delivery_race_has_one_consistent_winner`, also on PostgreSQL). Migration `0010_cancel_docs`. Sending `job.cancelled` to Maritera is built but **off** (`MARITERA_CANCEL_EVENT_ENABLED=false`): Maritera has no schema for it and its repository must not be changed. |
| D6 Driver milestones | RESOLVED (Maritera sync PARTIALLY RESOLVED) | Six ordered milestones, backend-enforced. Drivers: own assigned job only, milestone types only (403 otherwise), no assignment/cancel/exception actions. Actor id/role + timestamp stored on every event, duplicates return the original event, backward moves 409, closed/cancelled 409. Tests cover assigned driver, other driver, unassigned driver, ops, admin. Only `truck.departed_pickup`, `truck.arrived_consignee`, `delivery.completed` are sent to Maritera; the other three are gated by `MARITERA_EXTENDED_EVENTS_ENABLED=false` because Maritera has no schema for them. |
| D7 Document security | PARTIALLY RESOLVED | Quarantine, scan, infected rejection (object deleted, audit row kept), scanner down/timeout leaves the file quarantined and undownloadable (423), never marked clean, `disabled` mode stored as `unscanned` and refused by the production gate, private authenticated access, per-document audit history, rescan by the maintenance worker. Verified with a fake scanner and a TCP clamd-protocol emulator (incl. timeout and refused connection). **Not verified against a real ClamAV** (none available here). |
| D7 Retention | PARTIALLY RESOLVED | Classes `pod`, `compliance`, `operational`, configurable by `RETENTION_*_DAYS`. **Defaults are 0 = no automatic expiry; no legal period is assumed.** Retention blocks deletion (409), soft delete, admin restore within `DOCUMENT_RECOVERY_DAYS` (30, needs approval), scheduled purge, audit rows (`document.delete/restore/expired/purged`). Values need your business/legal approval. |
| D8 Vehicle categories | RESOLVED | Unknown category: 422 listing the six supported ones. Valid category with no free truck: job is created and stays unassigned. No substitution (strict matching unchanged). Aliases such as `reefer` map to `Refrigerated`. Empty value accepted as "not specified". Existing rows untouched by the migration. |
| Add Truck | RESOLVED | Registration (format + uniqueness, case-insensitive, DB unique index, migration refuses to run if duplicates exist), category, capacity + unit check, region, status, driver, server persistence, idempotent create, concurrent duplicate test (4 requests: 1 created, 3 rejected). Photo: `POST/GET /trucks/{id}/photo`, PNG/JPG/WEBP, 5 MB, signature check, scanned (refused if scanner unavailable), stored privately, admin/ops write, drivers read only their own truck. UI sends the photo after creating the truck. The truck grid still shows the local preview image; displaying the server copy needs an authenticated image fetch (not wired, to keep the layout unchanged). Photo storage uses the same bucket as documents (see section 5). |
| Fleet rules (type, region, capacity) | RESOLVED | All three on in `render.yaml` and required by the production gate; region override separate from `force`, admin/ops only, reason of 10+ chars, audited; four-way concurrent assignment test passes on PostgreSQL. |
| Compliance fields | RESOLVED (format only) | GSTIN, vehicle registration, E-Way Bill, container number validated server-side on create/edit paths and returned by the APIs, kept in audit history. These are **local format/check-digit checks. Nothing is verified with GST, VAHAN or NIC.** |
| Idempotency | RESOLVED with listed exceptions | Durable key on job create, bulk import, shipment update, notes, truck create, maintenance create, assign/release (both routes), status, cancel, milestones, pickup requests, document upload. Replay after `kill -9` of the API returned the same job and created no duplicate (local rehearsal below). Exceptions, by design: PATCH/PUT/DELETE set-state calls (naturally repeatable), truck photo (replaces), driver-account provisioning (one-time password is never stored for replay; a retry returns 409 on the email), API-client create/rotate (admin, returns a one-time secret). |

## 2. Maritera integration

Full contract, evidence and the step-by-step staging run: `PORTLINE_MARITERA_INTEGRATION_CONTRACT.md`.

| Item | Status |
|---|---|
| Contract review (endpoints, envelope, HMAC v2, supported and disabled events) | RESOLVED. Documented from both codebases; missing contracts marked PENDING. |
| Unsupported events cannot vanish or look synced | RESOLVED. They are stored as `not_synced` with a reason, shown in the outbox manager, never sent, never `delivered`; replay is refused (409) until sendable. |
| Payloads match Maritera's schemas | RESOLVED locally. Found and fixed: `truck.assigned` not sent for UI assignments; departed, gate-in and delivery payloads missing required fields; POD upload sent nothing. A departure without GPS or container number is `not_synced` (nothing invented). |
| Outbox reliability (atomic write, retry, dead letter, replay, duplicates, ordering, restart, two workers) | RESOLVED locally, 11 new tests (`test_maritera_delivery_reliability.py`). Ordering: later events of a job wait for an earlier one's retry. |
| Creation first: no event of a job is sent until its `job.created` is delivered (blocked creation holds the job's events; unrelated jobs continue; replaying creation releases the rest in order) | RESOLVED locally on PostgreSQL (`test_blocked_job_created_holds_the_jobs_events_and_replay_releases_them_in_order`). |
| Admin supplies origin/destination for a held UI `job.created` | RESOLVED locally on PostgreSQL (validation, no overwrite, failed replay releases nothing, creation first then waiting events in order, no duplicates, unrelated jobs unaffected). API only; no UI form. Every UI-created job needs this until the UI collects origin/destination. |
| Six integration corrections (placeholders, UI `job.created`, 4xx/429, per-job ordering, POD clean gate, cancelled-job inbound) | RESOLVED locally, 18 new tests (`test_integration_corrections.py`), on PostgreSQL and SQLite. No placeholder recipient data is sent (held as `not_synced`, admin recovery via replay `supply`). Behaviour changes to know: with `MALWARE_SCAN_MODE=disabled` no POD event is sent; UI jobs without origin/destination have `job.created` held as `not_synced` until supplied; the web UI does not collect recipient name or address. Details in the contract document. |
| Portline output accepted by Maritera's own verifier | RESOLVED as a local cross-check: 5 real events accepted, 4 tampered/expired requests rejected, using a read-only copy of Maritera's code. **Not a live Maritera test.** |
| The 14 scenarios against real Maritera staging | **BLOCKED**: Maritera is not ready and no staging URL or keys were provided. Steps are in section 9 of the contract document. No success is claimed. |
| Cancel and three extra milestones | BLOCKED on Maritera: no schemas exist. Portline records them as `not_synced`; flags stay off. |

## 3. Infrastructure

| Item | Status |
|---|---|
| Private S3 bucket, IAM, encryption | **BLOCKED** (your AWS/S3 account). Code supports S3; production gate requires it. |
| Malware scanning service (ClamAV) | **BLOCKED** (needs a running clamd and `CLAMAV_HOST`; production gate requires it). |
| Backup/restore | PARTIALLY RESOLVED. `scripts/backup_restore_test.sh` run against local PostgreSQL 16: dump, restore into an empty database, 17 tables with identical row counts and the same revision (`0010_cancel_docs`). Not run against Render Postgres or S3 versioning. |
| Render env verification | PARTIALLY RESOLVED. `render.yaml` checked by test (fleet flags true). Actual dashboard values not visible to me. The demo service keeps `DEMO_LOGIN_ENABLED=true` and `MALWARE_SCAN_MODE=disabled`; both are refused when `APP_ENV=production`. Do not put real customer data in the demo service. |
| Docker images | **BLOCKED here**: no Docker daemon in this environment, so the build was not run. |
| Full stack start, health, restart | PARTIALLY RESOLVED. uvicorn against PostgreSQL 16 with the outbox worker: `/health` ok, `kill -9`, restart, same idempotency key returned the same job (JOB-2026-000014), one row, mismatched body gave 409. Docker Compose not run. |
| Mobile device testing | NOT STARTED (needs a device). |

## 4. Test results (exact)

Run in `apps/api` with the project virtualenv.

| Command | Result |
|---|---|
| `ruff check app tests` | All checks passed |
| `python -m mypy app` | Success: no issues found in 37 source files |
| `python -m pytest -o addopts= -q -rs` (SQLite) | 228 passed, 1 skipped (the skip is the PostgreSQL-only migration test) |
| `TEST_DATABASE_URL=postgresql+psycopg://…/pl_final python -m pytest -o addopts= -q -rs` (PostgreSQL 16) | 229 passed, 0 failed, 0 skipped (includes migration up/down/up and the four-way concurrent assignment test) |
| `alembic upgrade head`, `downgrade 0009`, `upgrade head`, `downgrade 0002`, `upgrade head` on PostgreSQL | all succeeded, final `0010_cancel_docs (head)`; duplicate-registration guard verified with seeded duplicates |
| `PYTHONPATH=apps/api python3 scripts/generate_openapi.py --check` | OpenAPI contract is fresh |
| `node legacy/tests/run.js` | 208 checks across 11 suites: all passing |
| `python3 scripts/lint_web_scripts.py` | OK, 14 inline script blocks |
| Docker build | not run (no daemon) |
| Real S3, real ClamAV, Maritera staging, mobile device | not performed |

Per file (collected): fleet 13, driver authorization 5, cancellation/milestones/documents/D8/truck photos/scanner sockets 25 (`test_final_business_rules.py`), compliance and documents 8, idempotency 5+2, outbox worker 12, HMAC 4, Maritera contract 1, Maritera delivery reliability 11, production gate 10, migrations 1 (PostgreSQL only), Fortline integration 14.

New test file `tests/test_final_business_rules.py` (25 tests): cancellation (unassigned, assigned, roles, idempotent, blocks, race, flag), driver milestones (sequence, other driver, unassigned driver, ops/admin, backward/duplicate/closed, key replay, Maritera gating), documents (quarantine, scanner down, infected, disabled, required without scanner, retention, restore, purge, expiry), D8, duplicate registration, photos, concurrent create, and the scanner over a real TCP socket.


### Latest run (after the six corrections, 2026-12-19, this sandbox)

| Command | Result |
|---|---|
| `pytest` on PostgreSQL 16 (full, after the two final blockers) | 250 passed |
| `pytest` on PostgreSQL 16 (full, plain `pytest`, no PYTHONPATH, after the pytest import fix) | 252 passed, 0 failed (local) |
| GitHub Actions #41 (all four jobs, PostgreSQL pytest on Python 3.12) | passed (owner-reported); #40 failed at collection and is superseded |
| `pytest` on SQLite (full, after the two final blockers) | 248 passed, 2 skipped (PostgreSQL-only tests) |
| `ruff check .` / `mypy app` | clean / clean (37 files) |
| OpenAPI `--check`, legacy `node legacy/tests/run.js`, `lint_web_scripts.py` | fresh / 208 checks pass / OK |

Still outstanding, not performed here: real S3 and IAM; real ClamAV and signature database; hosted Maritera staging (the 14 scenarios); official Docker image build and compose verification; mobile device testing; production backup and restore verification; final document-retention decisions (periods left at 0 = keep, 30-day recovery window is a placeholder).

## CI status and release checklist

GitHub Actions evidence (supplied by the owner from the GitHub Actions page; not re-checked from this sandbox): run **#40** on `d3af44e` ("Complete Portline integration hardening") **failed** in "Pytest against PostgreSQL" at collection (`ModuleNotFoundError: No module named 'tests'`; Lint, Legacy and OpenAPI jobs were green). It is an earlier failed run, **superseded by run #41** on `3139a65` ("Fix pytest imports in GitHub Actions"), which **passed all four jobs**, including PostgreSQL pytest on Python 3.12. The fix is one line in `apps/api/pyproject.toml` (`pythonpath = ["."]`; `tests` is a namespace package). Run #38/#39 record an earlier, mistaken push of four unrelated files and its revert; the revert restored the previous content.

**What is verified, and where.** Verified locally in this sandbox and by CI #41: the code, the 252 backend tests on PostgreSQL 16 (CI: Python 3.12), lint, type check, OpenAPI freshness and the legacy suite. **Not verified by anyone yet:** everything below. No production or staging infrastructure is claimed to work.

| # | Outstanding item | Type | Status | Notes |
|---|---|---|---|---|
| 1 | Real S3 bucket and IAM key (versioning, encryption, least privilege, `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` set in Render) | Infrastructure + configuration | NOT DONE | Code path exists and is tested against a fake client only. `render.yaml` selects `s3` but does not declare the AWS credential variables |
| 2 | Real ClamAV with official signature database and `CLAMAV_HOST` | Infrastructure + configuration | NOT DONE | Scanner protocol tested against a test socket only. Demo runs with scanning `disabled` |
| 3 | Hosted Maritera and Portline staging run of the 14 scenarios | Infrastructure + configuration (then code fixes if it fails) | NOT DONE | Signature and payloads were checked against a read-only copy of Maritera's verifier only |
| 4 | Official Docker image build and compose start | Infrastructure (CI or Docker host) | NOT DONE | No Docker daemon was available |
| 5 | Production backup and restore drill (PostgreSQL PITR, S3 versioning) | Infrastructure | NOT DONE | Local backup/restore script matched 17 tables on a local database only |
| 6 | Mobile and responsive testing on real devices | Testing task (no code yet) | NOT STARTED | UI was deliberately not changed |
| 7 | Document-retention periods and recovery window | Business decision | OPEN | Retention left at 0 = keep; 30-day recovery window is a placeholder |
| 8 | Coordinated HMAC v2 rollout (Portline sends v1+v2; then `HMAC_REQUIRE_V2=true` on Maritera) | Configuration, coordinated across both services | NOT DONE | Order of steps is in `docs/GO_LIVE.md` |
| 9 | Production secrets and deployment configuration (`APP_ENV=production`, strong `JWT_SECRET`, seed passwords, CORS, `FORTLINE_*`, remove demo values, separate worker service) | Configuration | NOT DONE | Demo values in `render.yaml` must not go to production |
| 10 | Origin/destination for UI-created jobs: admin replay today, or collect them at job creation | Business decision, then a code task if the UI should collect them | OPEN | Admin API workflow works; there is no UI for it (by decision) |
| 11 | Where recipient name and consignee address come from (driver app or ops entry) | Business decision, then code | OPEN | Portline sends neither unless a real value exists |
| 12 | Maritera schemas for `job.cancelled`, `truck.arrived_pickup`, `pickup.completed`, `truck.in_transit` | Maritera code task (not in this repo) | OPEN | Disabled by default in Portline |

## 5. Remaining external dependencies

1. S3-compatible private bucket with encryption, versioning and a least-privilege key.
2. A ClamAV (clamd) service reachable by the API.
3. A ready Maritera staging deployment with URL and keys, to run the 14 scenarios; Maritera schemas for `job.cancelled`, `truck.arrived_pickup`, `pickup.completed`, `truck.in_transit`, and its cancelled-job behaviour (contract section 10).
4. A Docker-capable machine or CI run for the image build and compose start.
5. Render production services, a managed Postgres with backups, and a restore rehearsal there.

## 6. Decisions I need from you

1. Retention periods for POD, compliance and operational documents (left at 0 = keep until deleted).
2. Recovery window after deletion (30 days is a placeholder).
3. Whether a driver may skip a milestone (currently allowed forward, never backward).
4. Whether a truck category may carry another category's cargo (currently strict self-only).
5. Whether one truck can carry several shipments (currently one active job per truck).
6. Whether ops may cancel a job that is already out for delivery (currently allowed until Delivered).
