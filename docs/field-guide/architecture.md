# Architecture

Portline is structured as a resilient road logistics system with transactional outbox guarantees and secure external contract APIs.

```mermaid
flowchart TD
    subgraph Browser ["Portline Web UI (Next.js + TypeScript; original plain-JS site still live)"]
        UI_Dispatch["Dispatch & Fleet Board"]
        UI_Driver["Driver Mode (Mobile Offline/Online)"]
        UI_Admin["Admin Outbox & API Keys"]
        UI_Impact["DB-Computed Impact Dashboard"]
    end

    subgraph API ["Portline API (FastAPI / Python 3.12)"]
        Router_Jobs["/api/jobs (CRUD, Assign, Milestones)"]
        Router_Fleet["/api/trucks (Availability & Fleet)"]
        Router_Webhook["/api/events/inbound (HMAC-SHA256)"]
        Router_Admin["/admin/outbox & /admin/clients"]
        Router_Contract["/api/contract-version & /health"]
        
        Svc_Outbox["Outbox Dispatcher (Exponential Backoff)"]
        Svc_Audit["Audit Log Recorder"]
        Svc_Rules["India Domain Validators"]
    end

    subgraph Storage ["Persistent State (PostgreSQL 16)"]
        DB_Shipments[("shipments / jobs")]
        DB_Trucks[("trucks & drivers")]
        DB_Outbox[("outbox_events")]
        DB_Inbound[("inbound_events")]
        DB_Audit[("audit_log")]
    end

    subgraph External ["External Parent System"]
        Fortline["Fortline (Ocean, Customs & AI Service)"]
    end

    UI_Dispatch -->|REST / JSON| Router_Jobs
    UI_Driver -->|REST / Multipart POD| Router_Jobs
    UI_Admin -->|Bearer JWT| Router_Admin
    UI_Impact -->|REST / SQL aggregations| Router_Jobs

    Router_Jobs --> DB_Shipments
    Router_Jobs --> Svc_Audit
    Router_Jobs -->|Enqueue Event| DB_Outbox
    Router_Fleet --> DB_Trucks

    Fortline -->|Signed Webhook Event| Router_Webhook
    Router_Webhook --> DB_Inbound
    Router_Webhook --> DB_Shipments

    Svc_Outbox -->|Poll & Send HMAC Webhook| Fortline
    Svc_Outbox --> DB_Outbox
```

### Key Architectural Pillars
- **Transactional Outbox**: Business mutations commit atomically with an `outbox_events` record. The dispatcher background process forwards events to external systems with retry and dead-letter handling.
- **HMAC-SHA256 Request Signing**: Webhooks and inbound calls are authenticated via shared secrets with canonical request body hashing and timestamp replay prevention (±300s window).
- **Audit Traceability**: Every state-changing write creates an immutable `audit_log` row capturing actor, entity, timestamps, and before/after diffs.
