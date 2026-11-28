# Limitations and Roadmap

### Current Limitations
- **Synthetic Customs Feed**: Live customs ICEGATE integration is not directly connected; customs status notifications are received via Fortline integration webhooks.
- **Single Currency**: Financial values (maintenance costs, freight charges) are denominated in Indian Rupees (INR ₹).
- **Single Tenant Deployment**: Designed for single-operator road fleets and dedicated third-party logistics (3PL) carriers. Multi-tenant carrier billing is planned for future iterations.

### Roadmap
1. **Direct ICEGATE EDI Integration**: Automated electronic filing of Bill of Entry and Shipping Bill documents via government API gateways.
2. **FASTag Toll Feed Telemetry**: Automatic toll plaza detection along national highways to refine estimated time of arrival (ETA) predictions.
3. **Multi-Stop Consignee Deliveries**: Support for split-load delivery itineraries on box trucks and flatbed vehicles.
4. **Offline Driver PWA**: Full offline sync with Background Sync API for deep rural corridors with zero cellular connectivity.

## Known limitations (checked in code, 2026-11-27)
- **Idempotency keys are kept in memory** (lost on restart, no expiry, not shared between replicas).
- **India validators are not enforced on input** yet (container, GSTIN, vehicle registration); they exist as tested functions.
- **The outbox worker runs inside the API process.** One replica is recommended; several would each deliver (safe, because receivers dedupe by `event_id`, but wasteful).
- **`webhook_secret`, `inbound_secret` and `webhook_api_key` are stored in clear text** (HMAC secrets must be readable to sign and verify). Protect the database and rotate on suspicion.
- **`contracts/openapi.json` is older than the code** (additive differences: `/api` alias paths, optional fields such as `weight_kg` and `cargo_description`). Regenerate with `python scripts/generate_openapi.py` and note it in `contracts/CHANGELOG.md`.
