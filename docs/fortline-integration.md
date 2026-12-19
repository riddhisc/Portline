# Fortline Integration Guide

**Integration Partner:** Fortline (Container Logistics, Ocean/Rail, Customs, Exceptions, & AI Copilot)  
**Authoritative Road Logistics Service:** Portline  
**Contract Version:** `1.0.0` (Schema Version `1`)  
**Shared Reference Format:** `job_ref` (e.g. `JOB-2026-000101`)

---

## 1. System Responsibilities & Boundaries

| Responsibility Domain | Owner System | Description |
| :--- | :--- | :--- |
| **First-mile Road Transport** | Portline | Truck and driver dispatch, factory/packhouse pickup, lorry receipt (LR), e-way bill generation, terminal gate-in. |
| **Last-mile Road Transport** | Portline | Port container pickup, inland transit, toll execution, consignee delivery, Proof of Delivery (POD) image upload. |
| **Fleet & Driver Telemetry** | Portline | GPS tracking, driver status transitions, vehicle maintenance, capacity allocation. |
| **Customs & Regulatory** | Fortline | Bill of Entry (BOE), Shipping Bill, ICEGATE customs examination, duty payments, out-of-charge orders. |
| **Ocean & Rail Transport** | Fortline | Vessel booking, container manifest, feeder vessels, bill of lading (BL), ocean milestones. |
| **Exception Desk & AI** | Fortline | Cutoff risk escalation, demurrage prediction, document anomaly detection, automated client notices. |

---

## 2. Event Envelope & Catalog

All events exchanged between Portline and Fortline utilize the unified envelope defined in [contracts/schemas/events/envelope.json](file:///contracts/schemas/events/envelope.json):

```json
{
  "schema_version": "1",
  "event_id": "c1f7b4c9-6a3f-4e08-9df5-bc1a357f8421",
  "job_ref": "JOB-2026-000101",
  "event_type": "truck.assigned",
  "occurred_at": "2026-11-26T12:00:00Z",
  "source": "portline",
  "data": { ... }
}
```

### 2.1 Outbound Events (Emitted by Portline -> Fortline)
1. `job.created`: New road freight job initialized.
2. `truck.assigned`: Vehicle and driver assigned to container leg.
3. `truck.departed_pickup`: Cargo loaded and en route to port or delivery node.
4. `container.gated_in_port`: Container successfully gated in at port terminal.
5. `road_leg.delayed`: Traffic, breakdown, or corridor delay identified.
6. `truck.arrived_consignee`: Vehicle arrived at destination delivery site.
7. `delivery.completed`: Goods handed over to consignee.
8. `pod.uploaded`: Proof of Delivery file attached and available for review.
9. `truck.compliance_issue`: Driver license, PUC, or permit warning detected.

### 2.2 Inbound Events (Emitted by Fortline -> Portline)
1. `shipment.customs_cleared`: Customs clearance achieved at gateway port.
2. `container.released`: Port terminal issued container release order; Portline creates automated `PickupRequest`.
3. `shipment.held`: Regulatory or customs hold applied; Portline locks transit progress.
4. `vessel.departed`: Ocean vessel departed from origin port.
5. `cutoff.at_risk`: Port gate cutoff deadline at risk; Portline prioritizes road dispatch.
6. `free_days.running_out`: Free time demurrage clock running out; urgent road pickup required.
7. `exception.opened`: Discrepancy or issue flagged by Fortline Copilot.
8. `exception.resolved`: Exception cleared and normal haulage resumed.
9. `document.approved`: Commercial invoice or shipping bill approved.

---

## 3. Webhook Delivery & Transactional Outbox

Portline guarantees **at-least-once delivery** of all outbound events using the Transactional Outbox pattern:
1. Every state mutation (e.g. creating a job, assigning a vehicle, driver recording gate-in) writes the state change and an `outbox_events` record within a **single database transaction**.
2. A background worker (enabled with `OUTBOX_WORKER_ENABLED=true`, every `OUTBOX_WORKER_INTERVAL_SECONDS`, default 5) picks up due events and sends each as an HTTP POST to the client's `webhook_url` with these headers:
   - `X-Api-Key`: the client's **`webhook_api_key`** (see below). Portline never sends a hardcoded or default key.
   - `X-Signature: t=<unix>,v1=<hex>,v2=<hex>`: HMAC-SHA256 using the client's `webhook_secret`. `v1` covers `"<t>." + raw body`; `v2` also covers the method and the path plus query (see section 5).
   - `Idempotency-Key`: the event's `event_id`, and `X-Request-ID: outbox-<event_id>` for tracing.
3. An event is marked `delivered` only after a 2xx response. If there is **no subscriber** or the subscriber has **no `webhook_api_key`**, the event stays `pending` with a clear `last_error` (it is never silently marked delivered, and a configuration problem does not use up delivery attempts).
4. Transient failures retry with exponential backoff plus jitter (about 4s, 8s, 16s, 32s) and move to `dead_letter` after `OUTBOX_MAX_ATTEMPTS` (default 10).
5. Administrators can inspect and replay events in the Outbox Manager (`#outbox`) or with `POST /api/admin/outbox/{event_id}/replay`. Receivers deduplicate by `event_id`, so a retry or replay is safe.

### 3.1 Connecting Fortline: the three secrets

Each API client (e.g. `fortline`) has separate credentials, so each can be rotated on its own:

| Credential | Direction | Where it is used |
|---|---|---|
| `api_key` (+ `inbound_secret`) | Fortline -> Portline | Fortline presents `X-Api-Key` and signs requests with `inbound_secret`. Portline stores only a hash of the key. |
| `webhook_secret` | Portline -> Fortline | Signs the events Portline sends. Fortline verifies with it. |
| **`webhook_api_key`** | Portline -> Fortline | Sent as `X-Api-Key` on every webhook delivery. Must equal the key Fortline expects (Fortline: `PORTLINE_INBOUND_API_KEY`). |

Set it with environment variables before seeding:

```bash
FORTLINE_WEBHOOK_URL=http://host.docker.internal:8002/api/integrations/portline/events
FORTLINE_WEBHOOK_API_KEY=<same value as PORTLINE_INBOUND_API_KEY in Fortline>
python -m app.seed --scenario sahyadri-jobs        # creates the client with these values
```

or on an existing database with the admin CLI (no API change):

```bash
python -m app.cli webhook-key --client fortline --key <value>      # or --generate
python -m app.cli webhook-url --client fortline --url <url>
```

Rotating a client with `POST /api/admin/clients/{id}/rotate` does **not** change `webhook_api_key` (the rotate response is part of the frozen contract); change it with the CLI and update Fortline at the same time.

---

## 4. End-to-End Workflow Examples

### 4.1 Export Workflow (e.g. Sahyadri Agro Table Grapes)
```mermaid
sequenceDiagram
    autonumber
    actor Driver as Portline Driver
    participant Portline as Portline API
    participant Fortline as Fortline System
    
    Portline->>Fortline: POST /events (job.created)
    Portline->>Fortline: POST /events (truck.assigned: MH04AB1234, Driver: Ramesh Patil)
    Driver->>Portline: POST /api/jobs/{ref}/events (truck.departed_pickup + GPS)
    Portline->>Fortline: POST /events (truck.departed_pickup)
    Driver->>Portline: POST /api/jobs/{ref}/events (container.gated_in_port: JNPT Terminal 4)
    Portline->>Fortline: POST /events (container.gated_in_port)
    Note over Fortline: Fortline manages customs clearance & vessel loading
    Fortline->>Portline: POST /api/integrations/fortline/events (vessel.departed: MSC Maya)
```

### 4.2 Import Workflow (e.g. Imported Reefer / Raw Materials)
```mermaid
sequenceDiagram
    autonumber
    participant Fortline as Fortline System
    participant Portline as Portline API
    actor Dispatcher as Portline Dispatcher
    actor Driver as Portline Driver
    
    Fortline->>Portline: POST /api/integrations/fortline/events (container.released)
    Note over Portline: Creates PickupRequest in Portline
    Dispatcher->>Portline: One-click "Assign Truck" via Operations UI
    Portline->>Fortline: POST /events (truck.assigned)
    Driver->>Portline: Driver records delivery & uploads POD photo
    Portline->>Fortline: POST /events (delivery.completed)
    Portline->>Fortline: POST /events (pod.uploaded)
```
<!-- integration-updates:start -->

---

## 5. Recent changes

- **Road events are emitted.** `road_leg.delayed`, `truck.arrived_consignee` and `truck.compliance_issue` are now sent to Fortline when a driver or dispatcher records them on a job. Required contract fields are filled in from the note when absent: `reason` for a delay, `consignee_address` and `arrived_at` for an arrival, and `issue_type` (default `other`), `severity` (`warning` unless `critical`) and `description` for a compliance issue.
- **Inbound informational events are kept.** `exception.opened`, `exception.resolved`, `document.approved`, `cutoff.at_risk`, `free_days.running_out` and `vessel.departed` add a line to the shipment history. They do not change the shipment's status.
- **Pickup requests.** Fortline calls `POST /api/pickup-requests` with `job_ref`, `container_no`, `from_node`, `to_address`. The `Idempotency-Key` header makes a retry safe.
- **Signature v2.** `X-Signature: t=<unix>,v1=<hex>,v2=<hex>`. `v1` is HMAC-SHA256 over `"<t>." + raw body`. `v2` is HMAC-SHA256 over `"v2.<t>.<METHOD>.<path-and-query>." + raw body` with the same secret. A receiver that sees `v2` verifies it and ignores `v1`. With `HMAC_REQUIRE_V2=true` a request without `v2` is rejected with `signature_v2_required`.
- **Delivery attempts.** `OUTBOX_MAX_ATTEMPTS` now defaults to 10, the delivery timeout allows a cold start (75 seconds, 15 for connect), and a batch stops after the first transient failure.
- **Maritera readiness.** Events with no Maritera schema, or that cannot be filled truthfully, are kept as `not_synced` in the outbox instead of being sent or dropped. See `PORTLINE_MARITERA_INTEGRATION_CONTRACT.md`.
<!-- integration-updates:end -->
