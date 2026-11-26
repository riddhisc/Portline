# ADR 0005: Contract Ownership, HMAC Request Signing, and Transactional Outbox Pattern

- **Status:** Accepted
- **Date:** 2026-11-26
- **Context:** Integration between Portline (Parent Road Freight Platform) and Fortline (Ocean, Customs & AI Exception Child Platform)

---

## Context
Portline manages road logistics (trucks, drivers, packhouse pickup, and container delivery to Indian ports like JNPT and Mundra). Fortline is being integrated to manage customs clearance, ocean shipping, freight forwarder exceptions, and AI monitoring. 

To ensure system reliability, autonomy, and security:
1. System boundaries must be decoupled: Portline should not rely on external mocks or brittle shared database access.
2. System-to-system communications require mutual trust, replay protection, and verifiable integrity across insecure network perimeters.
3. Outbound event publishing must never fail silently or lose events due to transient network drops or downstream maintenance.

---

## Decisions

### 1. Provider-Led Contract Ownership
Portline acts as the provider of the road logistics domain and authoritatively owns the integration contract:
- The contract is specified in `contracts/openapi.json` (OpenAPI 3.1.0) and JSON Schemas under `contracts/schemas/events/*.json`.
- A machine-readable `schema_version = "1"` is enforced across all event payloads and exposed via `GET /api/contract-version`.
- Any schema changes must be versioned and documented in `contracts/CHANGELOG.md`.

### 2. Dual Authentication with HMAC-SHA256 Request Signing
- All UI users authenticate via short-lived JWT access tokens with refresh tokens.
- All system-to-system API callers authenticate using API keys (`X-Api-Key`), which are stored hashed with SHA-256 in the `api_clients` table.
- Mutating requests require HMAC-SHA256 signature verification via the `X-Signature: t=<unix>,v1=<hex>` header.
- Replay attacks are strictly prevented by enforcing a $\pm 300\text{s}$ timestamp tolerance window.
- Idempotency is supported on all mutating POST endpoints via the `Idempotency-Key` header with 24-hour response caching.

### 3. Transactional Outbox Pattern for Webhook Delivery
- All outbound events emitted by Portline (`job.created`, `truck.assigned`, `container.gated_in_port`, etc.) are persisted to an `outbox_events` table inside the exact same database transaction that updates business state.
- A background outbox dispatcher delivers events to registered client webhooks with exponential backoff and up to 10 retry attempts before moving to dead-letter status.
- Admin APIs (`/api/admin/outbox/*`) allow operations engineers to monitor delivery latency and replay failed deliveries.

---

## Consequences
- **Positive:**
  - Zero event loss even if Fortline or intermediate network routes experience outages.
  - Replay and tampering attacks are cryptographically impossible.
  - Portline can run independently as a production road logistics service without hard coupling to Fortline.
- **Negative / Trade-offs:**
  - Clients must implement HMAC signature calculation when making API calls.
  - Requires database storage for outbox queues and idempotency cache entries.
