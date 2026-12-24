# Portline final functional audit

Scope: functionality, backend, database, security and reliability. Logo, favicon, icons, CSS, colours, typography and layout were not changed. The only UI edits are form fields and messages (see section 2).

**Recommendation: NO-GO for real customer data today.** The code-level gaps listed in the brief are largely closed and tested, but several items need infrastructure or credentials that were not available. They are listed under "Not done / blocked". Nothing below claims a live integration worked.

## 1. Fleet assignment
Implemented (`app/services/fleet.py`, `fleet_rules.py`, migrations `0008_assignment_history`, `0009_region_override_history`):
- Lock order is always shipment then truck (`SELECT ... FOR UPDATE`), so concurrent assignments serialise on PostgreSQL. SQLite (dev/tests only) uses an in-process lock.
- Blocks: truck in maintenance (status or an in-progress maintenance record), truck already assigned (needs explicit `force` = reassign), truck marked in use, a stale second shipment still pointing at the truck, a driver login linked to more than one truck, delivered shipments.
- `assignment_history` table records every assigned / reassigned / released action with truck, driver name, reason and actor. Assign, reassign, replace, manual release, delivery and shipment deletion all write to it.
- Trucks are released on delivery and on shipment deletion. **There is no "Cancelled" shipment status in the domain**, so release-on-cancellation cannot exist until one is defined (decision D4).
- Capacity unit is defined: truck `cap` is tonnes ("28 t"), shipment `weight` is kilograms. Parsing is in `fleet_rules.py`.
- Compatibility rules, per the owner's decisions of 2026-12-17, **enabled by default and set explicitly in `render.yaml`** (`FLEET_ENFORCE_TRUCK_TYPE`, `_REGION`, `_CAPACITY` = `true`). With `APP_ENV=production` the API refuses to start if any of them is false (`tests/test_production_gate.py`, `test_rules_are_enabled_in_deployment_config`). Existing Render services created before this change must have the three variables set in the dashboard or rely on the code default (true).
  1. **Vehicle type, strict.** `fleet_rules.py` holds an explicit table: each category is compatible with itself only; aliases (for example "reefer" = Refrigerated, "flat bed" = Flatbed) only normalise spelling. No category substitutes for another. Cannot be overridden. Shipments without a requested type are not checked.
  2. **Region, block by default, override with reason.** A cross-region assignment returns 422 `region_mismatch`. A separate request pair `region_override` + `region_override_reason` (at least 10 characters) allows it, only for signed-in `admin` or `ops` users (viewers/drivers get 403 from the route; partner API clients get 403 `override_not_permitted`). The existing `force` flag still means "reassign a truck that is busy" and does **not** bypass the region rule. History (`assignment_history`, migration 0009) stores actor, truck region, shipment region and reason, and the audit log entry carries the same details. The web panel asks for the reason with a prompt after a region refusal (admin/ops only).
  3. **Capacity, strict.** Truck `cap` is read as tonnes, shipment `weight` as kg; load above the rated capacity is refused (6,000 kg on a 6 t truck passes, 6,001 kg and +10% fail). No margin, not overridable. If either value cannot be read the assignment is refused (`capacity_unverifiable`). Truck creation now rejects a capacity that is not a number of tonnes.
  - The web app mirrors all three checks before applying an assignment (so the screen does not show a wrong state) and the API repeats them; auto-assign picks the first truck that passes all checks. Existing demo shipments with a mismatching type, region or weight can no longer be assigned to those trucks.
- Route compatibility (road-leg distance, corridor) is **not implemented**; there is no rule source.
- Tests: `tests/test_fleet_rules.py` (history, maintenance, delivery release, optional rules, 4-way concurrent race with exactly one winner). The race test passes on SQLite and on PostgreSQL 16.

## 2. Transport compliance
- Validators already existed and were already enforced by the API schemas: ISO 6346 container check digit, GSTIN modulo-36, standard and BH-series vehicle registrations, 12-digit E-Way Bill, validity at 200 km/day (`calculate_eway_validity`). Fields persist (migration 0007) and edits keep the old and new value in the shipment history and the audit log.
- New: the shipment edit panel has container number, GSTIN, E-Way Bill number and generated-date fields; the truck edit form and the Add Truck dialog have a registration field (Add Truck creates the truck through `POST /trucks` in API mode, one registration per truck). All validate in the browser (`window.PLValidate` in `data-adapter.js`, mirroring the API) and the API repeats every check. The job API (`JobCreate`/`JobOut`) now also carries `gstin`, `eway_bill_no`, `eway_generated_at` and the assigned truck's `vehicle_registration`, so Maritera-created jobs, ops and driver views see the same data. Wording says "format check only, not verified with GST / E-Way Bill / VAHAN".
- **No government verification exists.** Nothing calls the GST portal, NIC E-Way Bill or VAHAN. E-Way Bill expiry is calculated, not looked up, and the 200 km/day figure is the standard-cargo default; over-dimensional cargo differs. The BH-series pattern should be checked against the current MoRTH notification.
- Remaining gap: the web app has no single-shipment create form (only bulk import and the API), so GSTIN/E-Way Bill are entered on the edit panel after import or through the API. Adding a create form is a UI change that was not made. Uploaded truck photos are not sent to the API (`src` is empty for API-created trucks); only 3D/photo metadata is local.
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
- Now also covered (optional header): shipment create, bulk import, update, notes, document upload, truck create and maintenance. The web adapter sends a fresh `Idempotency-Key` with every command POST (reused on the automatic token-refresh retry). PUT/DELETE endpoints (driver save, truck update/delete, document delete) are state-setting and left without keys. A document upload whose database commit fails after the object is written to storage can leave an orphan object (logged; the lifecycle policy should expire it).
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

## 9. Test results (this sandbox, 2026-12-17; superseded by the latest run in `PORTLINE_FINAL_STAGING_CHECKLIST.md`, now 252 passed on PostgreSQL 16 and GitHub Actions #41 green)
| Check | Result |
|---|---|
| Backend pytest, SQLite | 191 passed, 1 skipped |
| Backend pytest, fresh PostgreSQL 16.15 | 192 passed (includes the 4-way concurrent assignment test and migration up/down/up) |
| Alembic upgrade head (0009), downgrade to 0002, upgrade again (PG) | passed (`test_migrations.py` updated: it still assumed head was 0003) |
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
- D1-D3 **decided and implemented** (strict type match; region match with force override; strict capacity, tonnes/kg, no margin). Still open: whether any truck category can carry another's cargo (a compatibility matrix instead of equality), and whether one truck may carry several shipments (not supported today).
- D4 Is there a Cancelled status, and what should it do to the truck and the Maritera event stream?
- D6 Should drivers be allowed to change milestones themselves in the web UI, and which ones?
- D8 Should a Maritera-created job with a vehicle type that no truck category matches (for example the default "Container truck") be refused at creation, or left for ops to resolve?
- D7 Retention period for documents and audit logs, and malware-scan policy (required or best effort).

## 11. Unresolved issues
- Production GO requires: real S3 with versioning/retention/backup proven by a restore; a managed PostgreSQL backup and restore rehearsal; a real Maritera staging lifecycle test; mobile driver testing; Docker build; HMAC secrets encrypted at rest; `APP_ENV=production` with demo login off; decisions D4-D8.
- Outbox worker inside the API process is not durable when the host sleeps; use a separate worker service.


---

## Update: final business rules (D4, D6, D7, D8), Add Truck photo, document security

Full status, evidence, exact test counts and remaining external dependencies are in `PORTLINE_FINAL_STAGING_CHECKLIST.md`. Summary of what changed in code:

- **D4 cancellation** (`app/services/cancellation.py`): admin/ops only, reason required, truck/driver released with history, actor/time/reason stored, idempotent, serialised against milestones and assignment by a shipment row lock (PostgreSQL) or process lock (SQLite). Maritera `job.cancelled` is gated off until Maritera has a schema.
- **D6 milestones** (`record_tracking_event`): ordered milestones, driver permission set, actor columns on `tracking_events`, duplicates return the original event, backward/closed/cancelled refused.
- **D7 documents**: quarantine key until scanned; `malware_scan_mode` (`required` / `disabled`); scanner errors keep the file `pending`; infected files are deleted and audited; `scan_status`, retention class/until, soft delete, restore, purge, audit history, maintenance loop in the worker.
- **D8**: explicit category validation on job and shipment create/update.
- **Add Truck**: unique registration (service check + partial unique index), photo upload/download with signature check, scan and permissions.
- Previous item "D7 malware-scan policy" is now decided as mandatory (`required`); retention periods remain open for you.
- Migration `0010_cancel_docs` (guards against duplicate registrations, marks pre-existing documents `legacy_unscanned`, which stay downloadable but are flagged for rescan).


---

## Update: Maritera integration readiness check

Details in `PORTLINE_MARITERA_INTEGRATION_CONTRACT.md` and section 2 of `PORTLINE_FINAL_STAGING_CHECKLIST.md`.

- **Defects found and fixed**: UI truck assignments never reached Maritera (`truck.assigned` is now emitted where both assign routes meet, including reassignment); departed, gate-in and delivery events lacked fields Maritera requires and would have been dead-lettered; uploading a POD document sent no `pod.uploaded`.
- **No silent loss**: new outbox status `not_synced` for events Maritera cannot accept (no schema, bad `job_ref`, missing required field). Visible, never sent, never `delivered`, replay refused until sendable. Admin replay is now audited and resets the retry time.
- **Ordering and concurrency**: later events of a job are held behind an earlier one that awaits retry; PostgreSQL workers take rows with `SKIP LOCKED`.
- **Tests**: `test_maritera_contract.py` validates every emitted event against the vendored schemas; `test_maritera_delivery_reliability.py` covers not-synced, order, outage and restart recovery, dead letter and replay, duplicates, POD gating. `jsonschema` was added to the dev dependencies.
- **Not done**: no real Maritera staging run (Maritera not ready, no credentials).

## Update: six approved integration corrections

Details in `PORTLINE_MARITERA_INTEGRATION_CONTRACT.md` (sections 4, 5, 6) and section 2 of the staging checklist. Tests: `tests/test_integration_corrections.py`.

1. **No placeholder recipient data.** `received_by` ("Not recorded") and `consignee_address` ("Consignee address not recorded") are no longer sent. Without a genuine value the event is `not_synced` and names the missing field. Recovery: `POST /admin/outbox/{event_id}/replay` with `{"supply": {...}}` fills only missing fields; event_id, payload and the original reason and data (in the audit log) are kept.
2. **UI-created jobs.** `POST /shipments`, bulk import and `POST /jobs` all emit exactly one `job.created`, in the job's own transaction, before any `truck.assigned` (a job without one gets it at its first assignment). Repeats and reassignment never add a second. If a UI job has no origin or destination, `job.created` is `not_synced` and all later events of that job wait until an admin supplies them and replays it.
3. **4xx isolation.** A permanent 4xx dead-letters only its own event; other events and jobs continue in the same tick. 429 honours `Retry-After`, counts no failure, never dead-letters, and stops that tick. 401/403 keep the event pending without burning attempts. 408, 5xx and network errors keep the old backoff.
4. **Per-job ordering.** A later event of a job is never sent while an earlier one is pending, including one in flight in another worker. PostgreSQL: per-job advisory lock plus a re-check. Reproduced the earlier race, then verified two real workers no longer reorder; unrelated jobs ran concurrently; crash after send, before commit, re-sends the same event_id.
5. **POD gate.** `pod.uploaded` only for a `clean`, live POD document, once per document. `unscanned`, quarantined, infected, rejected and deleted documents emit nothing. Manual POD events need such a document (409 `pod_document_required`). **Behaviour change:** with `MALWARE_SCAN_MODE=disabled` no POD event is sent.
6. **Contract doc and cancellation.** Ordering text corrected (per job, not global). `port_node` default labelled UNVERIFIED. New regression tests: inbound events cannot reopen a cancelled job.

## Update: final two blockers

- **Creation first.** A job's other events are not sent while its `job.created` is `not_synced`, `pending` or `dead_letter`. They stay pending with original IDs, payloads and timestamps; unrelated jobs continue. Replaying `job.created` (with `supply` for missing origin/destination) sends it first, then the waiting events in order in a second pass. Jobs with no `job.created` row are not held. This supersedes the earlier statement that later events were not held back.
- **Recipient info.** Never invented; `delivery.completed` and `truck.arrived_consignee` stay `not_synced` until an admin supplies the real value through replay (blank refused, only missing fields, `supply` refused on non-`not_synced` events so nothing is re-sent altered). Same event ID, audit keeps original reason and data, one delivery. No UI change.
- Tests: `test_integration_corrections.py` (now 21).

Open points from the six-corrections change: the web UI does not collect recipient name or consignee address, so delivery and arrival events recorded from it wait as `not_synced` until supplied; whether Maritera wants those fields from the driver app is Maritera's/the business's decision.

## Update: origin/destination workflow check

Already supported by the replay `supply` mechanism; only validation was tightened (blank, control-character and over-long values are 422; a partial or still-blocked supply is checked before anything is stored). Workflow documented in the integration contract (section 6). Tests: `test_admin_supply_of_origin_and_destination_workflow`, `test_unrelated_job_keeps_syncing_while_another_is_held`. Limitation: API only, no UI form.

## Update: CI status and what is verified

GitHub Actions evidence (supplied by the owner from the GitHub Actions page; not re-checked from this sandbox): run **#40** on `d3af44e` ("Complete Portline integration hardening") **failed** in "Pytest against PostgreSQL" at collection (`ModuleNotFoundError: No module named 'tests'`; Lint, Legacy and OpenAPI jobs were green). It is an earlier failed run, **superseded by run #41** on `3139a65` ("Fix pytest imports in GitHub Actions"), which **passed all four jobs**, including PostgreSQL pytest on Python 3.12. The fix is one line in `apps/api/pyproject.toml` (`pythonpath = ["."]`; `tests` is a namespace package). Run #38/#39 record an earlier, mistaken push of four unrelated files and its revert; the revert restored the previous content.

- **Verified (local sandbox, and CI #41 for the build and test jobs):** all functionality in this audit, the six integration corrections, the creation-first rule and the admin supply/replay workflow (`tests/test_integration_corrections.py`).
- **Not verified, still outstanding:** real S3/IAM, real ClamAV with official signatures, hosted Maritera staging, official Docker image, production backup and restore drill, mobile testing, retention decisions, coordinated HMAC v2 rollout, production secrets and configuration. Typed list in `PORTLINE_FINAL_STAGING_CHECKLIST.md` ("CI status and release checklist").
- **Admin-only requirement:** UI-created jobs have no origin/destination; an admin must supply them through `POST /admin/outbox/{event_id}/replay` before any of that job's events reach Maritera. API only; no UI.
- The recommendation above stays **NO-GO for real customer data** until the outstanding items are done.
