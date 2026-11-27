# How to Use Portline

### 1. Operations & Dispatch Management
- Navigate to `#shipments` to view all active import and export jobs, their container IDs, ports, assigned trucks, and ETAs.
- Use the **Operations ▾** menu:
  - **Fleet and Vehicles** (`#fleet`): Review fleet availability, filter by region and truck category, assign drivers, or log maintenance records.
  - **Driver Mode** (`#driver`): Clean, high-contrast mobile interface for on-the-road drivers to select their assigned run, log real-world milestones (Departed Pickup, Gated In, Consignee Arrival, Delivered), and capture PODs.
  - **Outbox Manager** (`#outbox`): Monitor external integration events queued for delivery, inspect payloads and transmission errors, and trigger manual replays.

### 2. Monitoring & Impact
- Open `#dashboard` for fleet distribution and shipment counts across Indian ports.
- Open `#impact` to view real, database-calculated delivery benchmarks: on-time completion rates, fleet utilization, and corridor turnaround statistics.

### 3. Fortline Integration
- External systems connect via authenticated API keys (`X-Api-Key` and `X-Signature` HMAC headers).
- Review `docs/api-collection/` for ready-to-run Postman and Bruno test collections.
