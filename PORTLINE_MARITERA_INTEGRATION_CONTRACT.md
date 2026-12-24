# Portline and Maritera integration contract

Status date: 2026-12-19. Portline is at Version 16 plus the changes in this document.

**How to read this.** Each statement is labelled:

- **VERIFIED** means it was read in the code of both systems (Portline's working tree and a read-only copy of Maritera's `main` as it was when I received it) or demonstrated by a local test.
- **PENDING** means no contract exists yet. I have not invented one.
- **NOT TESTED LIVE** means no real Maritera deployment was called. Nothing in this document is evidence of staging success.

Maritera's repository was not modified. Maritera is still finishing its own blocker work, so re-read its code before running the staging steps in section 9; anything below can have moved.

## 1. Direction and endpoints

### Portline to Maritera (event webhook)

| Item | Value | Status |
|---|---|---|
| Endpoint | `POST /api/integrations/portline/events` (an alias `/api/v1/integrations/portline/events` also exists) | VERIFIED in Maritera `app/api/v1/portline_webhook.py` |
| Target URL setting in Portline | `webhook_url` on the API client named `fortline` (`FORTLINE_WEBHOOK_URL`, or `python -m app.cli webhook-url`) | VERIFIED |
| Success response | HTTP 200 with `status` of `processed`, `already_processed` or `flagged` | VERIFIED |
| Other Maritera integration endpoints (`GET /api/integrations/portline/jobs`, `/status`, `/outbox`, `/poll-repair`, `/scenarios/...`) | Maritera-side tools. Portline does not call them and does not depend on them. | VERIFIED, not required |

### Maritera to Portline (what Maritera calls)

Maritera's client (`app/services/portline_client.py`) calls these Portline routes. All exist in Portline's `contracts/openapi.json`.

| Maritera call | Portline route | Status |
|---|---|---|
| Contract check | `GET /api/contract-version` | VERIFIED present |
| List / read jobs | `GET /api/jobs`, `GET /api/jobs/{job_ref}`, `/legs`, `/events` | VERIFIED present |
| Send inbound events | `POST /api/integrations/fortline/events` | VERIFIED present |
| Create pickup request | `POST /api/pickup-requests` | VERIFIED present |

Portline's route path still says `fortline` for compatibility with the existing contract. Renaming it would break Maritera's client, so it is unchanged.

## 2. Authentication and signature

**Portline to Maritera. VERIFIED in code on both sides, and demonstrated locally** (section 8, item 1).

| Header | Value |
|---|---|
| `X-Api-Key` | The client's `webhook_api_key`. It must equal Maritera's `PORTLINE_INBOUND_API_KEY`. Portline never sends a default key. |
| `X-Signature` | `t=<unix seconds>,v1=<hex>,v2=<hex>`, HMAC-SHA256 with the client's `webhook_secret`, which must equal Maritera's `PORTLINE_TO_FORTLINE_SECRET`. |
| `Idempotency-Key` | The event's `event_id`. Maritera rejects a mismatch with the body (400 `idempotency_key_mismatch`). |
| `X-Request-ID` | `outbox-<event_id>`, for tracing only. |
| `Content-Type` | `application/json`. The body is compact JSON and is signed as sent. |

- `v1` signs `"<t>." + raw body`.
- `v2` signs `"v2.<t>.POST.<path-and-query>." + raw body`. The path is the path of the configured `webhook_url`. If the URL goes through a proxy that rewrites the path, `v2` fails.
- Maritera uses `v2` when present and ignores `v1`. With `HMAC_REQUIRE_V2=true` a request without `v2` is refused (`signature_v2_required`).
- Timestamp tolerance is 300 seconds. Server clocks on both sides must be in sync.
- Maritera fails closed: no configured key gives 401 `inbound_auth_unconfigured`.

**Maritera to Portline** uses the same scheme with the client's `api_key` and `inbound_secret` (`FORTLINE_TO_PORTLINE_SECRET` in Maritera). VERIFIED in code.

## 3. Event envelope

Every event, VERIFIED against `contracts/schemas/events/envelope.json` (identical to Maritera's vendored copy, and Maritera's `SHA256SUMS` check passes):

```json
{
  "schema_version": "1",
  "event_id": "<uuid>",
  "job_ref": "JOB-YYYY-NNNNNN",
  "event_type": "<see section 4>",
  "occurred_at": "<ISO 8601 UTC>",
  "source": "portline",
  "data": { }
}
```

No other top-level fields are allowed. A `job_ref` that does not match the pattern is refused by Maritera (422 `invalid_job_ref`), so Portline does not send it (section 5).

## 4. Events Portline sends

### 4.1 Supported: Maritera has a schema, Portline sends them

Required `data` fields come from Maritera's schemas. A test (`test_required_field_table_matches_the_vendored_schemas`) keeps Portline's copy identical to the schema files.

| `event_type` | Required `data` fields | Sent when |
|---|---|---|
| `job.created` | `job_ref, customer_name, type, origin, destination, port` | A job is created, by any route: `POST /jobs`, the web UI (`POST /shipments`) or bulk import. Exactly one per job, in the same transaction as the job, and always before the job's first `truck.assigned` (a job that pre-dates this rule gets it at its first assignment). If the UI job has no origin or destination, the event is `not_synced` naming them and the job's later events wait behind it (section 6, Ordering); an admin supplies the real values (section 6, Recovery). |
| `truck.assigned` | `job_ref, truck_id, truck_name, truck_class` (also sends `driver_name, driver_phone, assigned_at`) | A truck is assigned or reassigned, from either the web UI route or the API route. Release does not send anything: Maritera has no schema for it (PENDING). |
| `truck.departed_pickup` | `container_no, location{lat,lng}` | A driver or ops records "departed pickup". Needs a container number on the job and a GPS location in the request. Without either, the event is recorded as `not_synced` (section 5). |
| `container.gated_in_port` | `container_no, port_node` | Gate-in is recorded. **UNVERIFIED ASSUMPTION:** `port_node` is filled from the job's `port` when the request gives none. Maritera's code only checks that the field is present; whether its value must match one of Maritera's port nodes has not been confirmed with Maritera. `gated_in_at` defaults to the event time. |
| `road_leg.delayed` | `reason` | A delay is recorded. |
| `truck.arrived_consignee` | `consignee_address` | Arrival is recorded. The address is sent only when a real one was given. Otherwise nothing is invented and the event is `not_synced` (`consignee_address` named in `last_error`) until an admin supplies it. |
| `delivery.completed` | `delivered_at, received_by` | Delivery is recorded. `received_by` is sent only when a real name was given; otherwise the event is `not_synced` (`received_by` named in `last_error`) until an admin supplies it. The web UI does not collect it today, so delivery events recorded from it wait for recovery. |
| `pod.uploaded` | `document_id, filename` | A proof-of-delivery document has scan status `clean` (on upload, or when released from quarantine), once per document. `unscanned`, quarantined, infected, rejected and deleted documents never produce it, so with `MALWARE_SCAN_MODE=disabled` no POD event is sent. A manual `pod.uploaded` event through `POST /jobs/{ref}/events` is accepted only when a clean, live POD document of that job exists (409 `pod_document_required` otherwise); its data comes from the stored document, and an already-announced document is not announced twice. The file itself is private and is not sent. |
| `truck.compliance_issue` | `issue_type, severity, description` | A compliance issue is recorded. |

### 4.2 Intentionally not sent: no Maritera schema yet (PENDING)

These are recorded in Portline's outbox with status `not_synced`. They are visible in the Outbox Manager and `GET /admin/outbox?status=not_synced`. They are never sent and never shown as delivered.

| Event | Portline meaning | Switch that enables sending (default off) |
|---|---|---|
| `job.cancelled` | An ops/admin user cancelled the job. Data: `job_ref, reason, cancelled_at, cancelled_by`. | `MARITERA_CANCEL_EVENT_ENABLED` |
| `truck.arrived_pickup` | Driver arrived at pickup | `MARITERA_EXTENDED_EVENTS_ENABLED` |
| `pickup.completed` | Pickup finished | `MARITERA_EXTENDED_EVENTS_ENABLED` |
| `truck.in_transit` | Truck moving to the consignee | `MARITERA_EXTENDED_EVENTS_ENABLED` |

The data fields above for these four are Portline's proposal and **not a verified contract**. Maritera must define them. Maritera currently stores unknown event types as `flagged` and does not crash (VERIFIED), which is why enabling the switches before Maritera has schemas would only create flagged records, not state changes.

## 5. Nothing disappears, nothing is falsely "synced"

VERIFIED by `tests/test_maritera_delivery_reliability.py` and `tests/test_maritera_contract.py`.

An event can only be `delivered` after a 2xx from every active subscriber. Otherwise it keeps one of these states, all visible to admins:

| Status | Meaning | Leaves the state by |
|---|---|---|
| `pending` | Waiting for first send or a retry | Delivery, or dead letter after `OUTBOX_MAX_ATTEMPTS` (10) |
| `delivered` | 2xx received | Replay (resends the same `event_id`) |
| `dead_letter` | All attempts failed | Admin replay |
| `not_synced` | Not sendable now. `last_error` says why: no published Maritera schema, `job_ref` not in `JOB-YYYY-NNNNNN` form (for example legacy shipments), or a required field has no source (for example no GPS location or container number). Nothing is invented to fill a field. | Admin replay, which is refused with 409 `not_replayable` until the reason no longer applies |

A missing webhook key or no subscriber keeps the event `pending` with a clear error and does not use up attempts.

## 6. Delivery behaviour

| Situation | Behaviour | Status |
|---|---|---|
| Atomicity | The business change and its outbox row are written in one database transaction. | VERIFIED |
| Retries | Exponential backoff with jitter (about 4s, 8s, 16s, 32s...), up to 10 attempts. | VERIFIED |
| Timeout | A request waits up to 75s (15s to connect) to allow a sleeping Render service to start. A timeout counts as a transient failure. | VERIFIED in code; not tested against Render |
| Maritera unavailable | The batch stops at the first transient failure so a down receiver is not hammered. Events stay `pending`. | VERIFIED |
| Duplicate delivery | At least once. The same `event_id` and `Idempotency-Key` are reused on every retry and replay. Maritera stores `event_id` and answers `already_processed` for a repeat. Replay never creates a new event row. | VERIFIED locally (Portline side by test; Maritera side by reading its code) |
| Ordering | Events are sent oldest first. A later event of a job is never sent while an earlier `pending` event of the same job exists, whether it waits for a retry or is in flight in another worker. On PostgreSQL each worker takes a per-job advisory lock for the send and re-checks for earlier pending events after getting it, so two workers cannot deliver one job's events out of order; unrelated jobs run concurrently. The guarantee is per job only, not global. Dead-lettered and `not_synced` events do not block the job (an admin may replay them later, so Maritera must accept late events). **Creation first:** while a job's `job.created` exists and is not `delivered` (`not_synced`, `pending` or `dead_letter`), none of that job's other events are sent; they stay `pending` with their original event IDs, payloads and timestamps, and unrelated jobs are not affected. After an admin replays `job.created` (supplying origin/destination if they were missing) it is sent first and the waiting events follow in order in the same dispatch. Jobs with no `job.created` row at all (legacy) are not held; Maritera would create a placeholder job for them. Maritera also ranks statuses and ignores older events (`STATUS_RANK`). SQLite (tests only) has no advisory locks. | VERIFIED locally (two real workers on PostgreSQL) |
| Two workers | PostgreSQL row locks with `SKIP LOCKED` plus the per-job advisory lock above. Duplicates are still harmless because of the dedupe above. | VERIFIED locally on PostgreSQL |
| Worker restart | State lives in the database. A restarted worker continues with the pending rows. A worker that dies after sending but before committing leaves the event `pending`; the advisory lock dies with its connection, and the event is re-sent with the same `event_id` and `Idempotency-Key`. | VERIFIED locally |
| Replay | `POST /admin/outbox/{event_id}/replay` (admin only, rate limited, audited). | VERIFIED |
| Maritera 4xx | A permanent 4xx (400, 404, 409, 410, 413, 422 and similar) parks only that event as `dead_letter` immediately, with the status and a body excerpt in `last_error`; the same job's later events and all other jobs continue in the same tick. 401 and 403 are credential problems, not event problems: the event stays `pending`, no attempt is burned, and the tick stops. 408 and 5xx and connection errors are transient: backoff, and the tick stops. | VERIFIED locally |
| Maritera 429 | `Retry-After` (seconds or HTTP date, clamped to 1 s to 1 h, default 30 s) sets that event's next attempt. It is not counted as a failure and never dead-letters. The tick stops sending so the receiver is not hammered; other events stay `pending` untouched. | VERIFIED locally |
| Recovery of `not_synced` | `POST /admin/outbox/{event_id}/replay` with `{"supply": {"received_by": "..."}}` fills only fields that were missing, keeps the event_id and payload otherwise, re-checks the contract, and audits the original reason and original data. Without a supply it still returns 409 while the event is blocked. Blank values are not accepted, and a body with `supply` on an event that is not `not_synced` is refused (409 `supply_not_applicable`), so an event is never re-sent with altered data. | VERIFIED locally |
| Duplicates on replay | Replay never creates a row: the event keeps its `event_id`, it is delivered once, and any repeat carries the same `Idempotency-Key`. | VERIFIED locally |
<!-- --> VERIFIED locally |

### Admin workflow: a UI job whose `job.created` is held

UI-created jobs have no origin or destination, so `job.created` is `not_synced` and the job's other events wait (nothing is sent for it). To release it, an admin (not ops, not drivers) calls
`POST /admin/outbox/{event_id}/replay` with `{"supply": {"origin": "<real origin>", "destination": "<real destination>"}}` (event IDs are in `GET /admin/outbox?status=not_synced`).

- Both missing fields must be given and be real: blank values, control characters or more than 255 characters are refused (422 `invalid_supply`). Fields that already have a value (customer, type, port, job_ref and so on) cannot be changed (422). A partial supply is refused (409 `not_replayable`) and nothing is stored or released.
- Nothing is inferred or defaulted; the values are whatever the admin types.
- On success the same event (same `event_id`, same `Idempotency-Key`, original timestamps) is sent first, then the job's waiting events follow in their original order with their original IDs and payloads. The audit log keeps the original reason, original data and supplied field names. A repeat replay with new values is refused (409) and sends nothing.
- If Maritera rejects the replayed `job.created` (for example a permanent 4xx), it becomes `dead_letter` and the job's other events stay pending; unrelated jobs are never affected.
- Limitation: there is no screen for this. It is an API call (the outbox manager does not offer a supply form, by decision: no UI changes). Until origin/destination are collected when a job is created in the UI, every such job needs this step.

## 7. Milestone names and status transitions

Driver milestones on `POST /jobs/{job_ref}/events`, in order (backward moves are refused with 409 `invalid_transition`; skipping forward is allowed; a repeat returns the original event):

1. `truck.arrived_pickup` (not sent, section 4.2)
2. `pickup.completed` (not sent)
3. `truck.departed_pickup` (sent; job status becomes `In transit`)
4. `truck.in_transit` (not sent; job status `In transit`)
5. `truck.arrived_consignee` (sent)
6. `delivery.completed` (sent; job status `Delivered`, truck and driver released)

Job statuses in Portline: `Ordered, Documentation, Customs, In transit, Out for Delivery, Delivered, Held, Cancelled`. Maritera's own states and ranks (VERIFIED in `portline_webhook.py`): `created 1, truck_assigned 2, departed_pickup 3, in_transit 3, delayed 3, compliance_issue 3, gated_in_port 5, arrived_consignee 5, delivered 6, pod_uploaded 7, completed 7`. There is no Maritera state for cancelled (PENDING).

Inbound events Portline accepts from Maritera: `shipment.customs_cleared`, `container.released`, `shipment.held`, `vessel.departed`, `cutoff.at_risk`, `free_days.running_out`, `exception.opened`, `exception.resolved`, `document.approved`. For a cancelled job, `container.released`, `shipment.held` and `shipment.customs_cleared` are recorded as `ignored` and do not change it (status, cancel reason and pickup requests; covered by regression tests for all three types, including replay of the same event id). The informational types only add a history note and never change status.

## 8. Cancellation requirements (PENDING on Maritera's side)

Portline side, VERIFIED: `POST /shipments/{ref}/cancel` and `POST /jobs/{ref}/cancel` (ops/admin, reason required). Cancelling releases the truck and driver, refuses later dispatch and milestones, and records a `job.cancelled` outbox row (sent only when `MARITERA_CANCEL_EVENT_ENABLED=true`).

Maritera must decide and publish:

1. The schema for `job.cancelled` (proposed fields: `job_ref, reason, cancelled_at, cancelled_by`).
2. What Maritera does with a cancelled job: a terminal state, what happens to open exceptions and its own tasks.
3. How it treats events arriving after cancellation, and whether it will send a cancellation to Portline (no such inbound event exists today).
4. Whether a cancelled job can be reopened. Portline has no reopen.

## 9. Evidence so far, and how to run the staging verification

### Evidence (local only, no live Maritera)

1. **Cross-check against Maritera's own verifier.** Portline's real outbox output (5 events: `job.created`, `truck.assigned`, `truck.departed_pickup`, `truck.arrived_consignee`, `delivery.completed`) was checked with a read-only copy of Maritera's `verify_hmac_signature` and `validate_event_payload`: 5 accepted, 0 rejected. A tampered body, a wrong secret, a different path and an expired timestamp were each rejected (`invalid_signature` x3, `timestamp_expired`). This is Maritera's code run on my machine, not a Maritera deployment.
2. **Schema conformance.** Every event produced by the real flows validates against the vendored schemas (`test_every_emitted_event_matches_the_vendored_contract`). This test found three real defects, fixed here: `truck.assigned` was never sent for assignments made from the web UI; departed, gate-in and delivery events were sent without the fields Maritera requires and would have been dead-lettered; a POD document upload sent nothing.

### Steps for the final end-to-end run (needs Maritera ready and its staging URL and keys)

Preparation (once):

1. In Maritera staging set `PORTLINE_INBOUND_API_KEY`, `PORTLINE_TO_FORTLINE_SECRET`, `FORTLINE_TO_PORTLINE_SECRET` and the Portline base URL. Keep `HMAC_REQUIRE_V2=true` on both sides.
2. In Portline staging set the client's values with the admin CLI: `python -m app.cli webhook-url --client fortline --url https://<maritera>/api/integrations/portline/events` and `python -m app.cli webhook-key --client fortline --key <same as PORTLINE_INBOUND_API_KEY>`. Make sure the client's `webhook_secret` equals Maritera's `PORTLINE_TO_FORTLINE_SECRET`.
3. Run `OUTBOX_WORKER_ENABLED=true` on the Portline worker. Confirm `GET /api/health` on both, and that Maritera's `GET /api/contract-version` call from its client succeeds.
4. Leave `MARITERA_CANCEL_EVENT_ENABLED` and `MARITERA_EXTENDED_EVENTS_ENABLED` off until Maritera confirms schemas for them.

Scenarios, in this order. After each step check `GET /admin/outbox` in Portline (status `delivered`) and the job in Maritera:

1. Create a job with a real-format container number and a `JOB-YYYY-NNNNNN` reference. Expect `job.created` delivered, job visible in Maritera.
2. Assign a truck from the web UI, then reassign. Expect `truck.assigned` twice.
3. As the assigned driver post `truck.departed_pickup` with a GPS location. Expect delivered; Maritera status `departed_pickup`.
4. Post `container.gated_in_port`, then `road_leg.delayed`, then `truck.compliance_issue`. Expect all delivered.
5. From Maritera send `shipment.customs_cleared`, then an `exception.opened` and `exception.resolved` pair. Expect Portline history lines and no status change.
6. Post `truck.arrived_consignee`, then `delivery.completed`. Expect Maritera status `delivered` and the truck released in Portline.
7. Upload a proof-of-delivery document (with the real scanner running). Expect `pod.uploaded` only after the document leaves quarantine.
8. Cancel a second, unfinished job. With the flag off expect a `not_synced` row. After Maritera ships the cancel schema, enable the flag, replay the row, and check the Maritera job state.
9. Duplicate delivery: replay a delivered event from the Outbox Manager. Expect Maritera `already_processed` and no second business effect.
10. Invalid signature: send a captured request with one body byte changed. Expect 401 `invalid_signature`. Send one with a timestamp older than 5 minutes. Expect `timestamp_expired`.
11. Outage: stop Maritera (or point the URL at a closed port), perform steps 1 to 3, confirm events stay `pending` with backoff, start Maritera, confirm they arrive in order and none is lost. Repeat with an outage longer than 10 attempts and recover through replay of `dead_letter` rows.
12. Ordering: during the outage in step 11, record two milestones, restore Maritera, and confirm the earlier milestone arrives first.

Record for each: the Portline `event_id`, the HTTP result and Maritera's response. Anything not run stays BLOCKED in the checklist.

### Status of the evidence

GitHub Actions evidence (supplied by the owner from the GitHub Actions page; not re-checked from this sandbox): run **#40** on `d3af44e` ("Complete Portline integration hardening") **failed** in "Pytest against PostgreSQL" at collection (`ModuleNotFoundError: No module named 'tests'`; Lint, Legacy and OpenAPI jobs were green). It is an earlier failed run, **superseded by run #41** on `3139a65` ("Fix pytest imports in GitHub Actions"), which **passed all four jobs**, including PostgreSQL pytest on Python 3.12. The fix is one line in `apps/api/pyproject.toml` (`pythonpath = ["."]`; `tests` is a namespace package). Run #38/#39 record an earlier, mistaken push of four unrelated files and its revert; the revert restored the previous content.

Everything marked VERIFIED in this document means verified locally (tests, and a read-only copy of Maritera's verifier), and for the build and test jobs also by CI #41. It does **not** mean verified against a hosted Maritera; that staging run, the coordinated HMAC v2 rollout and the production secrets are still outstanding (see the staging checklist).

## 10. What Maritera must provide before the integration can pass

1. A reachable staging deployment, with the three secrets and the inbound key agreed.
2. Schemas for `job.cancelled`, `truck.arrived_pickup`, `pickup.completed`, `truck.in_transit` (or a decision that it does not want them), plus how a cancelled job behaves (section 8).
3. A decision on what it does with late events from dead-letter replays.
4. Where `received_by` and `consignee_address` should come from (the driver app, ops entry). Portline no longer sends placeholders; without genuine values these events wait as `not_synced`. Also confirmation of what `port_node` must contain.
5. A way to give Portline GPS on departure, or confirmation that `location` should be optional. Today a departure without GPS is not synchronised.
