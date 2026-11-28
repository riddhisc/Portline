# ADR 0006: Per-client webhook API key and an automatic outbox worker

Status: accepted (2026-11-27)

## Context
- The outbox dispatcher sent a hardcoded `X-Api-Key: outbound` to every subscriber. Fortline (the
  receiver) tightened its inbound check to accept only its configured key, so deliveries would be
  refused with 401, and a shared constant is not a credential.
- A subscriber with no subscriber configured caused events to be marked `delivered` and discarded.
- Nothing called the dispatcher automatically; events were only sent when an admin clicked
  "dispatch" or the seed ran.

## Decision
1. `api_clients.webhook_api_key` (migration 0003). The worker sends this value, never a default.
   Empty means "not configured": the event stays `pending` with a clear `last_error`, no HTTP call is
   made and no delivery attempt is consumed.
2. With no subscriber at all, events stay `pending` (nothing is dropped).
3. Provisioning without any API change: `FORTLINE_WEBHOOK_API_KEY` / `FORTLINE_WEBHOOK_URL` for the
   seed, and `python -m app.cli webhook-key|webhook-url` for an existing database. The rotate
   endpoint deliberately does not touch this key because its response model is part of the frozen
   contract.
4. A background worker runs inside the API process (FastAPI lifespan) when
   `OUTBOX_WORKER_ENABLED=true`. Backoff is exponential with jitter; dead-letter after
   `OUTBOX_MAX_ATTEMPTS` (default 5). Every request also carries `Idempotency-Key` (= `event_id`).

## Consequences
- Three independent secrets per client (inbound key + secret, webhook secret, webhook key) that can be
  rotated separately.
- At-least-once delivery stays the guarantee; receivers must dedupe by `event_id` (Fortline does).
- With several API replicas each would run a worker; duplicates are harmless but wasteful. A single
  worker process (or a leader lock) is the next step if the service is scaled out.
- The webhook key is stored in clear text because it must be sent; protect the database accordingly.
