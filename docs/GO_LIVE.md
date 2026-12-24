# Portline Go-Live: Render + Neon Free Tier

This is a click-by-click guide for the repository `riddhisc/Portline`, branch `main`.
It does not require a credit card, but free-tier availability and quotas can change.

## 1. Create the two Neon projects

1. Open [Neon](https://neon.tech) and sign in with GitHub.
2. Click **New project** and create `portline-prod`.
3. Choose a nearby region, keep the free plan, and copy the **direct** connection string.
4. Create a second free project named `fortline-prod` for the Fortline application.
5. Keep the two projects separate. Portline's `DATABASE_URL` must point to `portline-prod`; Fortline's database variable must point to `fortline-prod`.
6. In each copied Neon string, replace only the scheme:

   ```text
   postgresql://USER:PASSWORD@HOST/DB?sslmode=require
   postgresql+psycopg://USER:PASSWORD@HOST/DB?sslmode=require
   ```

   Use the **direct** connection string, not the pooled string. Preserve the password, host, database name, and `sslmode=require` query parameter.

## 2. Create the Render Blueprint

1. Open [Render](https://render.com), sign in with GitHub, and choose the free workspace.
2. Click **New** → **Blueprint**.
3. Select the GitHub repository `riddhisc/Portline` and branch `main`.
4. Confirm that Render found the repository-root `render.yaml`.
5. Review the two resources before applying: Docker web service `portline-api` and static site `portline-web`. Both are free-plan resources; no Render Postgres resource is created because Neon is the database.
6. Click **Apply**. Render will create the resources and show the environment-variable forms marked **Sync** or **Generate**.

## 3. Fill the Portline API variables

Enter these before the first deploy. Never paste secrets into Git, issues, screenshots, or this document.

| Variable | Value source | Required value |
| --- | --- | --- |
| `PORT` | Blueprint | `8000`; the image listens on `$PORT` |
| `INSTALL_DEV` | Blueprint | `false`; production image omits test/lint tools |
| `DATABASE_URL` | Neon `portline-prod` | Direct string rewritten to `postgresql+psycopg://...` |
| `JWT_SECRET` | Render **Generate value** or a local password generator | A new long random value; never the development default |
| `CORS_ORIGINS` | The deployed `portline-web` URL | The exact `https://...onrender.com` frontend origin, with no trailing slash |
| `SEED_ADMIN_PASSWORD` | You | A new strong password for `admin@portline.demo` |
| `SEED_OPS_PASSWORD` | You | A new strong password for `ops@portline.demo` |
| `SEED_VIEWER_PASSWORD` | You | A new strong password for `viewer@portline.demo` |
| `STORAGE_BACKEND` | Blueprint | `s3` in `render.yaml`. Needs a real private bucket; the demo has none unless you create one |
| `STORAGE_S3_BUCKET`, `STORAGE_S3_REGION`, `STORAGE_S3_PREFIX`, `STORAGE_S3_ENDPOINT_URL` | You / your S3 provider | Bucket and region (prefix defaults to `portline-documents`; endpoint only for S3-compatible providers) |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | You / IAM | Read by boto3's standard credential chain, not by Portline's settings. Declared in `render.yaml` without values: enter them in the Render dashboard. Use a least-privilege key limited to the bucket and prefix. Not verified: no real S3 or IAM was available |
| `MALWARE_SCAN_MODE`, `DEMO_LOGIN_ENABLED`, `SKIP_SEED` | Blueprint | The Blueprint ships the **demo** values (`disabled`, `true`, `true`). For staging or production remove the demo `MALWARE_SCAN_MODE` and `DEMO_LOGIN_ENABLED` values and set `SKIP_SEED=true`: scanning then defaults to `required` and needs `CLAMAV_HOST`; with `APP_ENV=production` the API refuses to start with scanning disabled or demo login on |
| `OUTBOX_WORKER_ENABLED` | Blueprint | `true` |
| `OUTBOX_MAX_ATTEMPTS` | Blueprint | `10` |
| `FORTLINE_WEBHOOK_URL` | Fortline deployment | Fortline's Portline inbound-events URL |
| `FORTLINE_WEBHOOK_API_KEY` | Fortline deployment | The value Fortline accepts as `PORTLINE_INBOUND_API_KEY` |
| `FORTLINE_CLIENT_API_KEY` | You / shared with Fortline | A random value of at least 24 characters |
| `FORTLINE_CLIENT_INBOUND_SECRET` | You / shared with Fortline | A random value of at least 24 characters |
| `FORTLINE_CLIENT_WEBHOOK_SECRET` | You / shared with Fortline | A random value of at least 24 characters |

Set all five `FORTLINE_*` values together, or leave all five blank. On startup, Portline creates or updates the `fortline` API client from them. The three client secrets and the webhook API key must be at least 24 characters. Use the same corresponding values in Fortline's configuration.

## 4. Fill the static site variable

1. Open the `portline-web` service's **Environment** page.
2. Set `API_URL` to the public Portline API URL, for example `https://portline-api.onrender.com/api`.
3. Save. The Blueprint build command writes `config.js` as `window.PORTLINE_CONFIG = { API_URL: "<value>" };` and publishes `apps/web` as-is.
4. Copy the final `portline-web` URL back into the API's `CORS_ORIGINS` value if Render assigned a different hostname, then redeploy the API.

## 5. Deploy in this order

1. Create both Neon projects and save both direct connection strings in the private paste sheet below.
2. Deploy the Fortline service, if it is being used, and record its public inbound-events URL and API-key mapping.
3. Apply this repository's Render Blueprint.
4. Set the API variables, especially Neon, JWT, seed passwords, CORS, and the five Fortline values.
5. Deploy `portline-api` and wait for the health check to pass.
6. Set `portline-web`'s `API_URL` to the API URL plus `/api` and deploy the static site.
7. Update `CORS_ORIGINS` with the final web URL and redeploy the API if necessary.

## 6. Test the live deployment

1. Open `https://<api-host>/health`; expect `{"status":"ok"}` and HTTP 200.
2. Open `https://<api-host>/ready`; expect HTTP 200 and the current migration head, `0010_cancel_docs`.
3. Open the web URL and sign in with `admin@portline.demo` and the password entered in `SEED_ADMIN_PASSWORD`.
4. Create one test job, verify it appears in the job list, and remove or clearly label it as a test.
5. In browser developer tools, confirm the API request has no CORS error and the response includes the web origin.
6. If Fortline is configured, confirm the `fortline` client exists on the Portline side and inspect the outbox for delivery or a retry status.

## 7. Free-tier behavior and limits

- Render free web services sleep after about 15 minutes without traffic and commonly take about a minute to wake. The first request can time out or be slow; retry after the service wakes.
- There is no shell on the free Render service. Migrations and seeding therefore run from the container start command, and Fortline client provisioning must use environment variables.
- Local disk is ephemeral and can be wiped on restart or redeploy. The Blueprint selects object storage (`STORAGE_BACKEND=s3`), which has not been exercised against a real bucket or IAM key; until it is, do not treat uploaded documents as durable. With `MALWARE_SCAN_MODE=disabled` (demo) documents stay `unscanned`, are flagged, and **no `pod.uploaded` event is sent**.
- Neon free projects have their own storage, compute, connection, and inactivity limits. Check Neon’s current dashboard limits before promising availability.
- A single API process is the intended free-tier shape. The outbox worker runs inside that process; multiple replicas would be wasteful.
- This guide does not claim high availability, zero-downtime deploys, guaranteed wake latency, or production-grade document retention.
- No card is required by this guide, but provider signup rules, quotas, and free-tier eligibility are controlled by Render and Neon and may change.

## Private paste sheet

Keep this section blank in Git. Fill it in a password manager or a private copy only.

```text
Neon Portline direct URL (rewritten):
Neon Fortline direct URL (rewritten):
Render API URL:
Render web URL:
CORS_ORIGINS:
JWT_SECRET:
SEED_ADMIN_PASSWORD:
SEED_OPS_PASSWORD:
SEED_VIEWER_PASSWORD:
FORTLINE_WEBHOOK_URL:
FORTLINE_WEBHOOK_API_KEY:
FORTLINE_CLIENT_API_KEY:
FORTLINE_CLIENT_INBOUND_SECRET:
FORTLINE_CLIENT_WEBHOOK_SECRET:
Fortline PORTLINE_INBOUND_API_KEY mapping:
Fortline database URL location:
Deployment date:
Operator:
```

## Optional one-click demo sign-in

Set `DEMO_LOGIN_ENABLED=true` on the Portline API service to show a **Continue as demo viewer (read-only)** button on the sign-in page. It signs in a dedicated `demo@portline.demo` user (change it with `DEMO_LOGIN_EMAIL`) that always has the `viewer` role. The user's password is random and never shown, so the button is the only way in, and the endpoint is rate limited. Leave it unset or `false` for a real deployment.

## Production switch and new settings (functional audit)
Set `APP_ENV=production` only when real data goes in. The API then refuses to start with the default JWT secret, demo login on, local-disk storage, SQLite, rate limiting off or localhost CORS origins.

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `production` enables the startup gate |
| `FLEET_ENFORCE_TRUCK_TYPE` / `_REGION` / `_CAPACITY` | `true` | Assignment compatibility rules (type must match; region must match unless `force`; load within capacity, truck `cap` in tonnes vs shipment weight in kg) |
| `IDEMPOTENCY_STALE_SECONDS` | `300` | Age after which an abandoned in-progress idempotency record is taken over |
| `CLAMAV_HOST`, `CLAMAV_PORT` | empty, `3310` | Optional malware scan of uploads via clamd |
| `MALWARE_SCAN_MODE` | `required` | `required`: uploads are quarantined until ClamAV says clean (scanner down = stays quarantined, never served). `disabled`: development only, rejected when `APP_ENV=production` |
| `CLAMAV_TIMEOUT_SECONDS` | `10` | Scanner connect/read timeout; a timeout leaves the document quarantined |
| `RETENTION_POD_DAYS`, `RETENTION_COMPLIANCE_DAYS`, `RETENTION_OPERATIONAL_DAYS` | `0` | Minimum retention per class; `0` = no automatic expiry. **Legal values need approval; none are assumed.** |
| `DOCUMENT_RECOVERY_DAYS` | `30` | Soft-deleted documents can be restored by an admin for this long, then purged |
| `COMPLIANCE_DOCUMENT_KINDS`, `POD_DOCUMENT_KINDS` | see config | Which document kinds fall in each retention class |
| `DOCUMENT_MAINTENANCE_INTERVAL_SECONDS` | `3600` | Worker cadence: rescan pending, expire, purge |
| `MARITERA_CANCEL_EVENT_ENABLED` | `false` | Send `job.cancelled` to Maritera. Maritera has no schema for it yet; keep off until it does |

Backups: enable PostgreSQL point-in-time recovery and rehearse a restore; enable S3 bucket versioning, default encryption and a retention/lifecycle rule. None of this is configured by the repository. See `PORTLINE_FINAL_FUNCTIONAL_AUDIT.md`.

## Maritera integration operations

What the code does today (verified locally and in GitHub Actions #41 on `3139a65`; **not verified against a hosted Maritera**):

- **Signing.** Every event carries `v1` and `v2` HMAC signatures. Roll out v2 in order: deploy Portline (sends both), confirm Maritera accepts `v2`, then set `HMAC_REQUIRE_V2=true` on Maritera. `HMAC_REQUIRE_V2` is read from the environment of the receiving service and is not in `render.yaml`. Secrets (`FORTLINE_CLIENT_*`) must match on both sides.
- **Order.** Events of one job are sent oldest first, one worker at a time per job. A job's `job.created` always goes first; while it is not delivered (`not_synced`, `pending` or `dead_letter`) none of the job's other events are sent. Other jobs are unaffected.
- **Retry.** Timeouts, connection errors, 408 and 5xx back off and stop that dispatch tick. 429 honours `Retry-After` without counting a failure. 401/403 keep the event pending without burning attempts. A permanent 4xx dead-letters only that event. After `OUTBOX_MAX_ATTEMPTS` (10) a transient failure also dead-letters.
- **Admin-only step for UI-created jobs.** Jobs created in the web UI have no origin or destination, so their `job.created` is held as `not_synced` and **all of that job's events wait**. An **admin** (not ops or drivers) must call `POST /admin/outbox/{event_id}/replay` with `{"supply": {"origin": "...", "destination": "..."}}` using the real values (find the event with `GET /admin/outbox?status=not_synced`). There is no screen for this. Blank, over-long or control-character values are refused, populated fields cannot be changed, and the event keeps its `event_id` and `Idempotency-Key`. The same call supplies `received_by` for `delivery.completed` and `consignee_address` for `truck.arrived_consignee`, which Portline never invents. Details: `PORTLINE_MARITERA_INTEGRATION_CONTRACT.md` sections 4 and 6.


## New web app (apps/web-next)

The Next.js replacement for `apps/web` has its own deployment guide: `apps/web-next/DEPLOY.md` (new Render static site, `API_URL`, and adding its address to `CORS_ORIGINS`). It has not been deployed or tested against the hosted API yet. Keep `portline-web` running until that checklist passes.
