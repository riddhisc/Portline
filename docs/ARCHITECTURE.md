# Portline architecture

Portline is the **road leg** of an India import/export job: trucks, drivers, jobs, a signed API, a delivery queue
(outbox), a driver mode with hands-free voice updates, a field guide and an impact page. Its partner, **Fortline**,
owns ocean, customs, documents and exceptions. The two systems exchange signed events about the same job, using a
shared reference such as `JOB-2026-000086`.

> Status: a working portfolio demo on free hosting. Customs, FASTag and vessel positions are **simulated**.

## 1. System context

```mermaid
flowchart LR
  user["Dispatcher, driver or reviewer"] --> web["Portline web (static site)"]
  web -->|"HTTPS + JWT"| api["Portline API (FastAPI)"]
  api --> db[("PostgreSQL (Neon)")]
  api --> outbox["Outbox worker (in the API process)"]
  outbox --> db
  outbox -->|"signed events"| fortline["Fortline API"]
  fortline -->|"signed events"| api
```

## 2. Components

| Component | Technology | Responsibility |
| --- | --- | --- |
| Web app (live) | `apps/web`: single `index.html` with plain JavaScript | Home, dashboard, impact, shipments, data centre, operations, field guide, guided tour |
| Web app (replacement, not yet deployed) | `apps/web-next`: Next.js (static export), React, TypeScript, Tailwind, TanStack Query and Table, Zod, Recharts | The same pages and features, plus numbered paging, typed API client with token refresh, voice commands and an Outbox page. See [ADR 0007](adr/0007-web-client-nextjs.md) |
| API | FastAPI, SQLAlchemy, Alembic | Authentication, jobs, trucks, drivers, shipments, API clients, outbox, webhooks |
| Database | PostgreSQL (Neon) | Business data, API clients, outbox events |
| Outbox worker | Runs inside the API process | Delivers events to Fortline with retries |

Both web apps read their API address from a small `config.js` file that is **generated at build time** from the
`API_URL` setting, so the same code can run locally and on Render. The new app runs in demo mode (data kept in the browser) when `API_URL` is empty, and signs in against the API when it is set.

## 3. Request and security model

- **Login:** JWT access tokens. Three seeded accounts exist: an admin, an ops user and a read-only viewer. Their passwords
  are supplied by environment settings at startup, never stored in the repository.
- **API clients:** other systems (Fortline) authenticate with an API key, which is stored only as a hash, and sign each
  request body with HMAC using a shared secret.
- **Fortline connection settings** (five values) must be set **all together or all left empty**; secrets must be at least
  24 characters. On startup Portline creates or updates the `fortline` API client from them.
- Cross-origin requests are limited to the web app's address (`CORS_ORIGINS`).

## 4. Delivery queue (transactional outbox)

When a job changes (created, truck assigned, departed, delivered, delay, proof of delivery, and so on), Portline saves the
event **in the same database transaction** as the change. A worker then delivers it to Fortline's webhook with the API key
and signature. Failed deliveries retry (up to 10 attempts) and stay visible in the queue, so an event is never silently lost
and can be replayed by an admin.

## 5. Driver mode and voice

Driver mode lets a driver step a job through loading, departure and delivery, and speak updates hands-free using the
browser's speech recognition (both web apps; the new one is in `apps/web-next/src/lib/voice.ts`). Voice is demo quality and, depending on the browser, audio may be processed by the browser vendor.

## 6. Deployment

- **Render free tier:** a Docker web service for the API and a static site for the web app. Migrations and seeding run
  at container start. The API sleeps after about 15 minutes idle and takes about a minute to wake.
- **Neon:** its own free Postgres project, separate from Fortline's.
- The outbox worker runs inside the API process; a single API instance is the intended shape.

## 7. Testing and continuous integration

The backend has **112 tests** that run against PostgreSQL, and the original web app has **208 UI checks**. The new web app has its own unit tests (`npm test` in `apps/web-next`) and a separate GitHub Actions workflow, `.github/workflows/web-next.yml`. Browser-level tests of the new app were run by hand against a local API; they are not part of the workflow.

## 8. Known limits

- Driver steps "loaded" and "departed" both send the event `truck.departed_pickup`, because of a limit in the shared contract.
- India-specific validators (container number, GSTIN, vehicle registration) exist as tested functions but are **not yet enforced** when users type data.
- Idempotency keys are kept in memory, so they reset when the service restarts.
- Uploaded files are lost when the free service restarts.
- Voice input relies on the browser's speech recognition.
- Customs, FASTag and vessel positions are simulated.
