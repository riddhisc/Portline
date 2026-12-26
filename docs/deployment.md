# Portline Deployment Guide: Free-Tier Infrastructure & Cold Starts

This guide documents deploying Portline on free or low-cost cloud hosting providers (e.g. Render, Railway, Fly.io, Supabase) and explains how Portline's architectural design guarantees message delivery across container sleep cycles.

---

### Free-Tier Provider Setup

#### 1. Database (PostgreSQL)
- **Supabase** / **Neon**:
  - Free managed PostgreSQL database.
  - Set `DATABASE_URL=postgresql+psycopg://user:password@ep-host.region.aws.neon.tech/neondb?sslmode=require`.
  - Run initial migrations: `alembic upgrade head`.

#### 2. Backend API (FastAPI)
- **Render** / **Railway** / **Fly.io**:
  - Deploy using `apps/api/Dockerfile`. For production build without test tooling:
    `--build-arg INSTALL_DEV=false`.
  - Environment variables (these are the names the code reads; see `apps/api/app/core/config.py`):
    - `DATABASE_URL`: PostgreSQL connection string (`postgresql+psycopg://...`).
    - `JWT_SECRET`: long random secret (at least 32 characters) for user tokens. **Never deploy with the default.**
    - `CORS_ORIGINS`: comma-separated allowed frontend origins.
    - `SKIP_SEED=true`: skips the demo users (`admin@portline.demo` etc. have published passwords) on a public deployment. Or set `SEED_ADMIN_PASSWORD`, `SEED_OPS_PASSWORD`, `SEED_VIEWER_PASSWORD`.
    - `OUTBOX_WORKER_ENABLED=true` and `OUTBOX_WORKER_INTERVAL_SECONDS`: automatic event delivery.
    - `FORTLINE_WEBHOOK_URL` and `FORTLINE_WEBHOOK_API_KEY`: where and with which key events are delivered to Fortline. The key must equal `PORTLINE_INBOUND_API_KEY` in Fortline.
  - **No shell on free tiers:** set `FORTLINE_CLIENT_API_KEY`, `FORTLINE_CLIENT_INBOUND_SECRET` and `FORTLINE_CLIENT_WEBHOOK_SECRET` (24+ characters each, random) together with `FORTLINE_WEBHOOK_URL` and `FORTLINE_WEBHOOK_API_KEY`. At every start the API creates or updates the `fortline` client from them (changing a value rotates it). Set all of them or none.
  - **Neon:** use the direct (non-pooled) connection string, in the form `postgresql+psycopg://USER:PASSWORD@HOST/DB?sslmode=require`.
  - Migrations run automatically on start (`alembic upgrade head`). To roll back one step: `alembic downgrade -1`.
  - Run a single worker process: the outbox worker runs inside the API process, and several replicas would each deliver events (receivers deduplicate by `event_id`, so this is safe but wasteful).

#### 3. Frontend Web Client
- **Cloudflare Pages** / **Vercel** / **Netlify**:
  - **Original site (currently live):** deploy static assets from `apps/web/` and set `API_URL`; the build command writes `config.js` as `window.PORTLINE_CONFIG = { API_URL: "<api url>" };`.
  - **New site (`apps/web-next`, not yet deployed):** root directory `apps/web-next`, build `npm ci && npm run build && printf 'window.PORTLINE_CONFIG = { API_URL: "%s" };\n' "$API_URL" > out/config.js`, publish directory `out`. Add its address to the API's `CORS_ORIGINS`. Full steps and a pre-switch checklist are in [`apps/web-next/DEPLOY.md`](../apps/web-next/DEPLOY.md).

---

### After deploy checklist

- Redeploy `portline-api` and `portline-web` with **Manual Deploy → Deploy latest commit**.
- Open the live site and confirm it shows only “Connecting to Portline…” before the sign-in box appears.
- Check the Render API logs for the client-IP warning and set `CLIENT_IP_HEADER` if needed.
- Wait for the Fortline repository steps; do **not** set `HMAC_REQUIRE_V2` yet.

### Cold-Start Behavior & The Outbox Pattern

Free-tier app containers (such as Render Web Services, Fly.io scale-to-zero machines, or similar container hosting platforms) may spin down after a period of inactivity depending on provider policies. When a new incoming webhook or user request arrives, a cold start delay can occur while the container boots. Always check current provider documentation for active tier quotas and execution limits.

#### How Portline Handles This Gracefully:
1. **Transactional Outbox Durability**:
   When a road milestone occurs (e.g., driver departs pickup, truck reaches consignee, container gated into port), Portline commits the event to the `outbox_events` table **in the exact same database transaction** as the shipment status update.
2. **Asynchronous Polling & Exponential Backoff**:
   - The outbox dispatcher periodically queries pending events (`status = 'pending'`).
   - If Fortline or the receiver container is sleeping during a cold start, the HTTP POST attempt times out or returns `502/503`.
   - The outbox marks the attempt, increases the backoff interval (`next_attempt_at = now + 2^attempts * 15s`), and releases the lock.
   - Once the receiving service finishes booting, the next dispatch run delivers the event with zero data loss.
3. **Idempotency Guarantee**:
   All outbound and inbound events carry an immutable `event_id` UUID. If network retry triggers delivery twice, the receiver deduplicates via `event_id` and returns `200 OK` safely.
4. **Dead-Letter Replay**:
   Events that exhaust retry attempts remain preserved with their exact stack trace in `outbox_events.last_error`. Operators can inspect and replay them via the **Outbox Manager** (`#outbox`) or `POST /admin/outbox/{event_id}/replay`.
