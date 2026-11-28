# Real vs Simulated Capabilities

Portline operates as a production road-leg execution engine. To maintain full transparency regarding the logistics stack:

**The Fortline link is a real API** (real HTTP endpoints, real HMAC-SHA256 signature verification, real schemas, transactional outbox delivery, and automatic retries). **Only customs, FASTag and vessel positions are simulated.**

| Feature / Subsystem | Status | Description |
|---|---|---|
| **Portline Core API** | **REAL** | Real FastAPI endpoints, real PostgreSQL relational schemas, OpenAPI contract, and role-based auth. |
| **Fortline Integration Link** | **REAL** | Real API link: real HTTP webhook delivery, HMAC-SHA256 signing, real payload validation, and transactional outbox. |
| **Driver Mode & Milestones** | **REAL** | Real HTTP updates, real camera POD uploads, real browser Geolocation API. (No fake GPS fallback; records "Location off" if denied). |
| **Transactional Outbox** | **REAL** | Atomic event creation with business state, exponential backoff, replay endpoints, and dead-letter queue. |
| **India Domain Validators** | **REAL, not yet enforced** | Working ISO 6346 check digit, GSTIN modulo 36 checksum, vehicle registration (standard and BH series) and e-way bill validity functions with tests. They are not yet applied to incoming job or shipment data, so an invalid container number is currently accepted. |
| **Port Gate Customs Systems** | *Simulated* | Indian Customs ICEGATE / Port Terminal Operating Systems (TOS) are simulated via Fortline webhooks. |
| **FASTag Toll Feeds** | *Simulated* | National Electronic Toll Collection (NETC) FASTag toll booth passes are simulated. |
| **Ocean AIS Vessel Coordinates** | *Simulated* | Deep sea vessel GPS tracks outside port limits are simulated. |
| **Demo Data (Seed Scenarios)** | *Synthetic* | High-fidelity synthetic Indian trucking corridors and realistic consignees created via real service-layer calls. |
