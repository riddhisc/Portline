# Portline API Collection

This directory contains executable API collections for Portline:
- **`portline_postman_collection.json`**: Postman v2.1 collection covering all Core API endpoints, Auth, Jobs, Driver Milestones, Available Trucks, Inbound Webhook (Fortline integration), and Admin Outbox management.
- Compatible with Postman, Insomnia, Bruno, and any OpenAPI/Postman collection importer.

### Environment Variables
| Variable | Default Value | Description |
|---|---|---|
| `baseUrl` | `http://localhost:8001` | FastAPI backend URL |
| `apiKey` | `pl_live_fortline_test_key_001` | HMAC/Bearer API key for client |
| `inboundSecret` | `whsec_fortline_inbound_secret_001` | Shared secret for signing inbound webhooks |
| `adminToken` | *(JWT from `/auth/login`)* | Bearer token for Portline Admin endpoints |

### Endpoints Covered
1. **System & Contract**:
   - `GET /health` (liveness)
   - `GET /ready` (database connectivity)
   - `GET /api/contract-version` (contract schema version)
2. **Auth**:
   - `POST /auth/login` (Admin/operator sign-in)
3. **Jobs & Road Leg**:
   - `GET /api/jobs` (list active jobs)
   - `GET /api/jobs/{job_ref}` (fetch single job by ref)
   - `POST /api/jobs` (create job with `job_ref`)
   - `POST /api/jobs/{job_ref}/assign-truck` (assign truck & driver)
   - `POST /api/jobs/{job_ref}/events` (post driver milestone)
   - `GET /api/trucks/available` (query available fleet by corridor)
   - `POST /api/pickup-requests` (create pickup for container release)
4. **Webhook**:
   - `POST /api/events/inbound` (HMAC signed Fortline events)
5. **Admin**:
   - `GET /admin/outbox` (filter by status)
   - `POST /admin/outbox/dispatch` (flush queue)
   - `POST /admin/outbox/{event_id}/replay` (replay dead letters)
   - `GET /admin/clients` (list clients)
   - `POST /admin/clients` (provision API client)
