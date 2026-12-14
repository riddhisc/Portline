# Portline Final Blocker Resolution

Date: 2026-12-14 (Asia/Calcutta)

Scope: Portline repository only. Maritera/Fortline was not modified.

## Status summary

| Original blocker | Status | Evidence / remaining condition |
|---|---|---|
| Durable document and POD storage | PARTIALLY RESOLVED | S3-compatible backend, private object access, encryption, cleanup compensation, and environment configuration added. A real production bucket, IAM policy, backup/restore test, and malware scanning still require infrastructure. |
| Distributed event idempotency | RESOLVED for Portline command persistence; externally unverified under multi-replica production load | `CommandIdempotency` and migration `0006_command_idempotency` now provide unique keys, request hashes, completed response replay, in-progress conflict handling, and durable restart recovery. Multi-replica load and crash-injection testing still require an infrastructure test environment. |
| Driver authorisation | PARTIALLY RESOLVED | Drivers can now be linked to users through `drivers.user_id`; job, milestone, and document access checks enforce assignment. Existing records need explicit user linking, and full driver regression coverage still needs to be added/run against representative assignments. |
| Fleet assignment enforcement | PARTIALLY RESOLVED | PostgreSQL row locks now serialize shipment/truck assignment decisions and existing availability/maintenance/release checks remain. Capacity/type/region rules require authoritative domain units and a compatibility decision; active frontend enforcement is still incomplete. |
| Transport compliance validation | PARTIALLY RESOLVED | GSTIN, vehicle registration, E-Way Bill fields, migrations, API validators, normalization, persistence, and audit paths now exist. Active frontend forms and government verification are still incomplete. |
| Real Maritera integration verification | BLOCKED | Requires partner/staging endpoint, credentials, shared HMAC configuration, and coordinated test window. Mock/fixture tests are not claimed as real integration evidence. |
| Windows test environment | RESOLVED for supported verification | Host DLL policy remains unchanged; Docker provided a supported isolated environment. Full PostgreSQL pytest and containerized mypy passed. |

## Root causes and implementation

### Storage

The previous implementation wrote to `STORAGE_DIR` on the application filesystem. `apps/api/app/services/storage.py` now includes `S3Storage`, selected with `STORAGE_BACKEND=s3`, `STORAGE_S3_BUCKET`, `STORAGE_S3_REGION`, `STORAGE_S3_PREFIX`, and optional `STORAGE_S3_ENDPOINT_URL`. Objects are private and read through authenticated API endpoints; no presigned/public URL is returned. Upload validation continues to enforce extension, declared MIME mapping, magic bytes, empty-file, size, duplicate, and document-count checks. Failed database commits perform best-effort object cleanup.

`render.yaml` now declares the storage configuration and sets `SKIP_SEED=true` as a production deployment guard. The actual bucket, IAM policy, retention, versioning, backup, restore, and malware-scanning decisions remain external configuration.

### Idempotency and outbox

The existing `TrackingEvent.idempotency_key` unique constraint prevents duplicate inbound tracking events. The outbox persists payloads, retries with backoff, dead-letters after the configured limit, and exposes replay/dispatch administration. These behaviors passed the existing outbox tests.

Continuation update: `_IDEMPOTENCY_STORE` has been removed. `CommandIdempotency` stores the request hash, in-progress/completed state, and JSON response in PostgreSQL. A unique key and `SELECT ... FOR UPDATE` prevent concurrent duplicate processing; completed responses replay after application restart. A duplicate that races while the first request is still running receives a safe conflict response and can retry with the same key. Retention/cleanup and production crash-injection tests remain operational follow-ups.

### Driver authorisation

`Driver.user_id` and migration `0005_driver_user` establish an explicit identity link. Driver access checks compare the authenticated user ID with the assigned truck’s driver user ID. The checks apply in the jobs service and document service, so they are not frontend-only controls. Unassigned or different-driver requests receive 403 without returning the protected record.

Operations/admin users retain existing access. Viewer users cannot upload documents. Drivers may upload only for their assigned shipment.

### Fleet and compliance

The existing domain model contains truck category, capacity text, region, maintenance, assignment, and shipment truck type, but it does not define a reliable capacity unit or compatibility matrix. Implementing guessed rules would risk rejecting valid operations, so the remaining fleet requirements are documented as unresolved pending a domain decision.

The existing rules module validates ISO 6346 check digits, GSTIN format/check digit, standard/BH registration formats, and E-Way Bill number/distance validity. Only container validation is currently attached to persisted job/shipment input. Local validation is not government verification.

Continuation update: `0007_compliance_fields` adds `trucks.vehicle_registration`, `shipments.gstin`, `shipments.eway_bill_no`, and `shipments.eway_generated_at`. Create/update schemas normalize and reject invalid local formats before persistence; service update history/audit records capture changes. The E-Way Bill distance-validity helper remains an explicit calculation requiring a trusted route distance and generation timestamp; no government API verification is claimed. The active static UI still needs compliance inputs wired into its operational forms.

## Files changed in this phase

- `apps/api/app/core/config.py` — object-storage settings.
- `apps/api/app/pyproject.toml` — boto3 dependency.
- `apps/api/app/services/storage.py` — S3-compatible backend and safe key handling.
- `apps/api/app/routers/documents.py` — backend selection and authenticated document access.
- `apps/api/app/services/documents.py` — assignment authorization and upload compensation cleanup.
- `apps/api/app/models/core.py` — driver-to-user relationship.
- `apps/api/app/schemas/core.py` — optional driver user ID.
- `apps/api/app/services/fleet.py` and `apps/api/app/routers/trucks.py` — persist driver identity linkage.
- `apps/api/app/services/jobs.py` and `apps/api/app/routers/jobs.py` — assignment-scoped driver checks.
- `apps/api/alembic/versions/0005_driver_user.py` — driver identity migration.
- `render.yaml` — storage and seed/deployment configuration.
- `apps/api/app/models/core.py` — command idempotency and compliance fields.
- `apps/api/app/services/jobs.py` and `apps/api/app/routers/jobs.py` — durable idempotency.
- `apps/api/app/services/fleet.py` — PostgreSQL assignment locks and registration persistence.
- `apps/api/app/services/shipments.py` and `apps/api/app/schemas/core.py` — compliance persistence/validation.
- `apps/api/alembic/versions/0006_command_idempotency.py` — durable command idempotency migration.
- `apps/api/alembic/versions/0007_compliance_fields.py` — compliance fields migration.
- `PORTLINE_RELEASE_READINESS.md` — updated audit status.

Earlier audit-phase changes remain in the working tree, including container persistence migration `0004_container_no`, security scope checks, storage path hardening, branding assets, and regression tests.

## Verification executed

Passed:

- `ruff check app tests` — passed.
- `python -m compileall -q app` — passed.
- `git diff --check` — passed.
- `docker compose -p portline-audit run --rm -w /tmp api sh -lc 'cp -r /app /tmp/portline && cd /tmp/portline && pip install --quiet ".[dev]" && python -m pytest -q && python -m mypy app'` — full PostgreSQL-backed pytest suite passed; containerized mypy passed with `Success: no issues found in 34 source files`.
- Final continuation run: same writable-copy Docker command after migrations `0006`/`0007`, durable idempotency, fleet locking, and compliance changes — full pytest passed and mypy reported `Success: no issues found in 34 source files`.
- Current-workspace focused run from a live-mounted source tree: `tests/test_command_idempotency.py tests/test_job_create_validation.py tests/test_migrations.py` — passed with the suite’s expected skip.
- Existing frontend legacy suite — 208 checks passed across 11 suites.
- Existing JavaScript syntax, manifest/icon, and web Docker build checks — passed in the previous audit phase.

Blocked/incomplete:

- Host pytest/mypy remain blocked by Windows Application Control DLL restrictions; no security policy was bypassed.
- One direct Compose runner command lacked dev tools because of image-cache/build-arg behavior and stopped before executing tests. The writable-copy container command above is the authoritative successful run.
- Real Maritera/Fortline lifecycle verification was not run. No partner endpoint or credentials were supplied.
- No real S3 bucket, IAM policy, backup/restore, antivirus service, or multi-replica concurrency environment was available.
- The active static frontend has not yet been changed to expose GSTIN, vehicle registration, E-Way Bill number, or E-Way Bill date fields; backend persistence is not equivalent to a completed operational form.

## External dependencies still required

1. Production S3-compatible bucket, private IAM policy, encryption/retention/versioning, backup and restore procedure.
2. Malware-scanning decision/service for uploaded documents.
3. Durable idempotency implementation decision and migration to PostgreSQL/shared infrastructure.
4. Driver-account provisioning and migration of existing truck drivers to `user_id`.
5. Fleet domain decisions for capacity units, truck type compatibility, and region/route rules.
6. Persisted GSTIN, vehicle registration, and E-Way Bill contract/ownership decisions.
7. Maritera/Fortline staging URL, credentials, shared secrets, clock coordination, and joint test window.
8. Coordinated HMAC v2 cutover and confirmation of partner acknowledgement/replay behavior.

## Precise external storage checklist

Before setting `STORAGE_BACKEND=s3` in production, the deployment owner must provide: a private bucket, least-privilege API permissions limited to the Portline prefix, default encryption/KMS policy, public-access blocking, versioning, retention/lifecycle rules, access logging without document contents, object-size policy, malware scanning/quarantine flow, encrypted backups, restore test evidence, and an application restart/redeploy test that downloads a previously uploaded POD through the authenticated API. Until this checklist is evidenced, storage is implemented but externally unverified.

## Security/deployment review

HMAC v2 is code-supported but requires coordinated cutover and `HMAC_REQUIRE_V2=true` only after partner staging confirmation. `SKIP_SEED=true` is present in Render configuration. Production owners must set exact HTTPS `CORS_ORIGINS`, verify platform HTTPS/trusted-proxy behavior, use secret-store values for all credentials, redact authorization/signature/document/PII fields from logs, and evidence PostgreSQL backup/PITR, migration rollback, and restore drills.

## Final recommendation

Portline is not production-ready. It is suitable for continued controlled staging with the verified code changes above, but public production must remain blocked until all Critical/High conditions are either implemented and tested or explicitly accepted by the operational owner with infrastructure evidence and Maritera sign-off.
