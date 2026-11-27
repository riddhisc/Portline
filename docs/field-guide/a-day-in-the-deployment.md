# A Day in the Deployment

### 06:00 — Morning Fleet Readiness
- The Portline dispatch team opens the **Fleet & Vehicles** board.
- Trucks stationed across key logistics corridors (JNPT, Mundra, Delhi NCR, Chennai) are inspected. Drivers (such as Ramesh Patil on Tata Prima `Haul-X 40`) confirm status and available vehicle capacities.
- Scheduled preventive maintenance checks ensure roadworthiness before container gate-in appointments.

### 09:30 — Inbound Release & Auto-Pickup Creation
- Container vessel finishes discharging at JNPT Terminal 3. Fortline (parent orchestration engine) notifies Portline via signed HMAC webhook: `container.released`.
- Portline's webhook handler automatically creates a **Pickup Request** linked to `JOB-2026-000001` with container details, consignee address in Chakan, and pickup time window.
- The dispatch manager assigns `Haul-X 40` with one click.

### 11:15 — Driver Mode Execution
- The assigned driver opens Portline's mobile-friendly **Driver Mode** (`#driver`).
- Driver views assigned job `JOB-2026-000001`, cargo details, and delivery instructions.
- Driver taps **Departed Pickup / Yard**. If device location is enabled, real coordinates are logged; if location permission is declined, the operational milestone records cleanly with `location: null` and displays "Location off" without breaking the audit chain.

### 14:45 — State Border & E-Way Bill Verification
- Truck crosses Maharashtra state checkpoint. E-Way bill number and validity period (calculated based on 200 km/day regulatory formula) are verified against the digital Lorry Receipt.

### 17:30 — Consignee Delivery & POD Upload
- Truck arrives at the customer warehouse.
- Driver taps **Delivered** and captures the physical Proof of Delivery (POD) document using the mobile camera.
- Portline stores the POD document, logs the milestone, and dispatches a signed `delivery.completed` and `pod.uploaded` event to Fortline via the transactional Outbox.
