# Maritera <-> Portline staging lifecycle test (run by a person; not run in CI)

Needs: a staging Portline API, a staging Maritera API, an API client created with `POST /admin/clients` (scopes `jobs:read jobs:write events:write`), the HMAC secret shared with Maritera, and `webhook_url` pointing at Maritera staging. Never use production data or paste secrets into tickets or logs.

Record the result (pass/fail, job ref, time, who ran it) in `PORTLINE_FINAL_FUNCTIONAL_AUDIT.md` section 6.

| # | Step | Expect |
|---|---|---|
| 1 | Maritera creates a job (`POST /jobs`, with `Idempotency-Key`) | 201; repeating the same request returns the same `job_ref`, no second job |
| 2 | Send the same request with a bad signature, then an old timestamp | 401 both; nothing created |
| 3 | Container released event from Maritera | Pickup request appears in Portline |
| 4 | Ops assigns a matching truck (type, region, capacity) | `truck.assigned` reaches Maritera once; assignment history has one row |
| 5 | Driver (own login) posts departed, gate-in, delay | Status changes; each event reaches Maritera once |
| 6 | Driver uploads POD, completes delivery | `pod.uploaded` and `delivery.completed` reach Maritera; truck is Available again |
| 7 | Replay the same inbound webhook twice | Second is `deduplicated` |
| 8 | Stop Maritera staging, perform a status change, restart it | Outbox shows retries with backoff, then delivery after recovery; nothing lost; a long outage ends in dead-letter and can be replayed from `/admin/outbox` |
| 9 | Another driver tries to read or update the job | 404 / 403 |
