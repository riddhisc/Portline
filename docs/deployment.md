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
  - Deploy using `apps/api/Dockerfile`.
  - Environment variables:
    - `DATABASE_URL`: Connection string to PostgreSQL.
    - `PORTLINE_SECRET_KEY`: Random 64-character hex key for HMAC signing and JWT auth.
    - `PORTLINE_ENV`: `production`.
    - `CORS_ORIGINS`: Comma-separated allowed frontend domains.

#### 3. Frontend Web Client
- **Cloudflare Pages** / **Vercel** / **Netlify**:
  - Deploy static assets from `apps/web/`.
  - Update `config.js` to point `PORTLINE_API_BASE` to your deployed API URL.

---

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
