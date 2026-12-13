# Rate limiting

Portline limits how fast one visitor or user can call the sensitive parts of its API. This stops password
guessing and anyone looping an expensive call such as a document upload or a bulk import.

It is **off unless `RATE_LIMIT_ENABLED=true`**. The Render blueprint (`render.yaml`) turns it on.

## What is limited

| Rule | Where | Limit | Counted per |
|---|---|---|---|
| `login` | `POST /auth/login` | 10 per minute | visitor IP |
| `login_account` | same | 5 per 5 minutes | email address tried |
| `refresh` | `POST /auth/refresh` | 30 per minute | visitor IP |
| `upload` | shipment documents, `POST /shipments/bulk` | 10 per minute | signed-in user |
| `admin_action` | create or edit users, create or rotate API clients, outbox replay and dispatch | 10 per minute | signed-in user |
| `api` | everything else except `/health` | 600 per minute | visitor IP |

The Fortline server calls this API too (polling jobs, sending events). Its traffic counts under `api`
and is far below 600 a minute. A blocked caller gets HTTP 429, a `Retry-After` header and the message
"Too many requests. Please try again in N seconds."

## Two layers

1. **Built-in limiter.** Counts in the API's own memory. It needs nothing else. Counts reset when the API restarts
   and each instance counts on its own (fine for one free-plan instance).
2. **Gatekeeper** (optional). When `GATEKEEPER_URL` and `GATEKEEPER_API_KEY` are set, the sign-in, upload and admin
   rules are also checked against your Gatekeeper service, which adds shared counts, temporary bans for repeat
   offenders and a dashboard. Each check has a 0.8 second budget; after 3 failures in a row Portline stops asking for
   30 seconds and uses the built-in limiter alone. Gatekeeper's "challenge" answer is treated as "blocked".

## Connect Gatekeeper

1. In Gatekeeper add a project `portline` with the rules in `docs/gatekeeper-rules.json` (check them with
   `gatekeeper validate docs/gatekeeper-rules.json`).
2. Create an API key for that project with the `check` scope.
3. On the `portline-api` Render service set `GATEKEEPER_URL` and `GATEKEEPER_API_KEY`.

## Which visitor IP is used

Render sits behind Cloudflare, which sets `CF-Connecting-IP` to the real visitor address and overwrites any value the
visitor sends. Portline reads that header (`CLIENT_IP_HEADER`) and deliberately ignores `X-Forwarded-For`, because
Render appends to whatever the visitor put there.
