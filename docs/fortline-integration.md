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
2. A background dispatcher polls pending outbox entries, signs each request using the client's `webhook_secret`, and sends HTTP POST to Fortline's configured `webhook_url`.
3. Retries use exponential backoff up to 10 attempts before dead-lettering.
4. Replay tools are available to administrators at `POST /api/admin/outbox/{event_id}/replay`.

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
