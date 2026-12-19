# Changelog - Portline Contracts

## [Unreleased]
### Added
- `POST /admin/outbox/{event_id}/replay` accepts an optional body `{"supply": {field: value}}` that fills required fields missing from a `not_synced` event (only missing fields; 422 `invalid_supply` otherwise). Portline no longer sends placeholder `received_by` / `consignee_address`.
- `POST /jobs/{ref}/events` with `pod.uploaded` returns 409 `pod_document_required` unless a clean, live POD document of the job exists. `job.created` is now also emitted for jobs created through `POST /shipments` and bulk import.
- `GET /api/auth/options` and `POST /api/auth/demo-login`: optional one-click read-only demo sign-in, off unless `DEMO_LOGIN_ENABLED=true`.
- `GET /api/jobs` accepts opt-in `sort=updated_asc` and `cursor` for keyset pagination over `(updated_at, job_ref)`. The next cursor is returned in the `X-Next-Cursor` response header and `X-Pagination: keyset` is always sent in this mode. The response body and the default ordering are unchanged; an invalid cursor returns 422 `invalid_cursor`.

- `POST /trucks/{truck_id}/driver/account` (admin only): creates a driver login and links it to the truck's driver; returns a one-time temporary password.
- Optional `Idempotency-Key` header on `POST /trucks/{id}/assign`, `POST /trucks/{id}/release`, `POST /shipments/{ref}/assign`, `/release` and `/status` (durable, PostgreSQL-backed, same semantics as the job endpoints).

- `AssignRequest` / `JobAssignTruckRequest`: optional `region_override` and `region_override_reason` (separate from `force`). A cross-region assignment is refused (422 `region_mismatch`) unless an admin or ops user sets `region_override` with a reason of at least 10 characters; partner API clients get 403 `override_not_permitted`. Actor, truck region, shipment region and reason are stored in assignment history and the audit log.
- `JobCreate`: optional `gstin`, `eway_bill_no`, `eway_generated_at` (validated locally). `JobOut`: `vehicle_registration`, `gstin`, `eway_bill_no`, `eway_generated_at`.
- Optional `Idempotency-Key` now also on `POST /shipments`, `/shipments/bulk`, `PATCH /shipments/{ref}`, `POST /shipments/{ref}/notes`, `POST /shipments/{ref}/documents`, `POST /trucks`, `POST /trucks/{id}/maintenance`.
- Assignment errors: 422 `truck_type_mismatch`, `region_mismatch`, `capacity_exceeded`, `capacity_unverifiable`, `override_reason_required`; 422 `invalid_capacity` on truck create.
- `POST /shipments/{ref}/cancel` and `POST /jobs/{job_ref}/cancel` (admin/ops users only, mandatory `reason` of at least 5 characters, idempotent): status becomes `Cancelled`, the truck and driver are released with assignment history kept, open pickup requests are cancelled. `JobOut` gains `cancelled_at` and `cancel_reason`. Cancelled jobs reject dispatch (409 `shipment_cancelled`), status changes (409), tracking events (409 `job_cancelled`). Cancelling a delivered job returns 409 `job_delivered`. `POST /shipments/{ref}/status` with `Cancelled` returns 400 `use_cancel_endpoint`. The `job.cancelled` outbox event is sent to Maritera only when `MARITERA_CANCEL_EVENT_ENABLED=true` (Maritera has no schema for it yet).
- Driver milestones on `POST /jobs/{job_ref}/events`: `truck.arrived_pickup`, `pickup.completed`, `truck.departed_pickup`, `truck.in_transit`, `truck.arrived_consignee`, `delivery.completed`, in that order. Drivers may send only these for their own assigned job (403 `milestone_not_permitted` otherwise); a repeated milestone returns the original event; going backwards returns 409 `invalid_transition`; a closed job returns 409 `job_closed`. `TrackingEventOut` gains `actor_id` and `actor_role`. Only `truck.departed_pickup`, `truck.arrived_consignee` and `delivery.completed` are sent to Maritera unless `MARITERA_EXTENDED_EVENTS_ENABLED=true`.
- Documents: `DocumentOut` gains `scanStatus` (`pending`, `clean`, `unscanned`, `legacy_unscanned`), `scannedAt`, `retentionClass`, `retainUntil`, `deletedAt`. Uploads are quarantined until scanned; a pending document downloads as 423 `document_quarantined`. `DELETE /documents/{id}` is now a soft delete (optional `reason` query parameter; 409 `retention_active` while under retention). New `POST /documents/{id}/restore` (admin) and `GET /documents/{id}/history`.
- `POST /trucks/{id}/photo` (admin/ops) and `GET /trucks/{id}/photo` (authenticated; a driver only for their own truck). `TruckOut` gains `photoUrl`. 409 `duplicate_registration` on truck create/update.
- Vehicle categories: `truck_type` / `truckType` on job and shipment create/update must be one of `Container truck`, `Box truck`, `Flatbed`, `Refrigerated`, `Tanker`, `Van` (known aliases such as `reefer` are mapped); anything else is 422 listing the supported categories.
- Outbox: `OutboxEventOut.status` can now also be `not_synced`. Events Maritera cannot accept (no published schema, a `job_ref` that is not `JOB-YYYY-NNNNNN`, or required contract fields with no source) are stored with the reason in `last_error`, are never sent and never shown as delivered. `POST /admin/outbox/{id}/replay` returns 409 `not_replayable` for such an event until it can be sent, and is now audited.
- Maritera is now told about every truck assignment (`truck.assigned`), including those made from the web UI route `POST /shipments/{ref}/assign` and reassignments; a proof-of-delivery document upload emits `pod.uploaded` once the file is released from quarantine.
- `truck.departed_pickup`, `container.gated_in_port` and `delivery.completed` now carry the fields Maritera's schemas require, taken from the request or the job (`delivery.completed` uses `received_by: "Not recorded"` when none is given). `truck.departed_pickup` without a GPS `location` is recorded as `not_synced`.

### Changed
- Outbox delivery keeps per-job order: a later event of a job is held while an earlier one waits for its retry. On PostgreSQL concurrent workers lock rows with `SKIP LOCKED`.
- `MALWARE_SCAN_REQUIRED` is replaced by `MALWARE_SCAN_MODE` (`required` default, or `disabled` for development). `APP_ENV=production` requires `required` and `CLAMAV_HOST`.
- Users with the `driver` role now only see their own shipment(s) and truck in `GET /shipments`, `GET /shipments/{ref}` (404 for others) and `GET /trucks`.
- `PUT /trucks/{id}/driver` rejects a `user_id` that is not an active driver account (422) or is already linked to another truck (409).
- Idempotency records now commit in the same transaction as the command; a stale `in_progress` record is taken over after `IDEMPOTENCY_STALE_SECONDS`.
- Document downloads send `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store`.
- OpenAPI freshness checks now compare API paths and schema properties, ignoring FastAPI patch-version metadata.

## [1.0.0] - 2026-11-26
### Added
- Standardized event envelope schema (`schema_version: "1"`).
- Outbound event schemas: `job.created`, `truck.assigned`, `truck.departed_pickup`, `container.gated_in_port`, `road_leg.delayed`, `truck.arrived_consignee`, `delivery.completed`, `pod.uploaded`, `truck.compliance_issue`.
- Inbound event schemas: `shipment.customs_cleared`, `container.released`, `shipment.held`, `vessel.departed`, `cutoff.at_risk`, `free_days.running_out`, `exception.opened`, `exception.resolved`, `document.approved`.
- REST API contracts for jobs, pickup requests, available trucks, and events.
- HMAC-SHA256 request signing protocol with replay prevention.
- Transactional outbox pattern specification.
