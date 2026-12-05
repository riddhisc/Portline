# CHANGES: verification and fixes pass (2026-11-27)

Scope: review of the repo as uploaded, fixes for what was wrong, **no change to `contracts/`**
(byte-identical to the upload).

## Fixed
| # | Problem found | Fix |
|---|---|---|
| 1 | Outbox worker sent a hardcoded `X-Api-Key: outbound`; Fortline now rejects it | New per-client `webhook_api_key` (migration `0003`, seed, CLI). Missing key = no request, event stays `pending`, clear `last_error`, no attempt consumed |
| 2 | Events with no subscriber were marked `delivered` and lost | They stay `pending` |
| 3 | Nothing ran the dispatcher automatically | Background worker in the API (`OUTBOX_WORKER_ENABLED`, interval and max attempts configurable); backoff now has jitter; every delivery carries `Idempotency-Key` and `X-Request-ID` |
| 4 | **Fresh database bug:** seeded jobs got hand-made `JOB-2026-0000NN` numbers, so the first `POST /api/jobs` hit a duplicate key | Seed uses the same generator as the API; generator no longer swallows PostgreSQL errors |
| 5 | Tests never ran on PostgreSQL (`TEST_DATABASE_URL` unset everywhere, CI included) | CI sets it; added a migration test (upgrade, downgrade -1, upgrade) |
| 6 | `test_parity_with_legacy_js` hung where Node exists (timers kept Node alive) and was silently skipped in Docker | `process.exit(0)`, 60 s timeout, explicit `pytest.skip` |
| 7 | BH plate rule accepted one trailing letter | Exactly two letters, no I or O; tests corrected |
| 8 | CI "OpenAPI freshness" step could not run (wrong import path, BOM, missing script) | `scripts/generate_openapi.py` with `--check` |
| 9 | Deployment guide named env vars the code does not read (`PORTLINE_SECRET_KEY`, `PORTLINE_ENV`) | Corrected to `JWT_SECRET`, `SKIP_SEED`, etc. |
| 10 | Docs claimed 10 retries and an always-running dispatcher | Now true: 5 by default, configurable |
| 11 | Dockerfile shipped dev tools and always seeded demo users | `INSTALL_DEV` build arg, `SKIP_SEED`, nginx security headers, `host.docker.internal` mapping |

## Added after you ran it in the browser (2026-11-28)
| # | Problem | Fix |
|---|---|---|
| 12 | **Dashboard showed "The dashboard could not be drawn".** The new "Pending Pickup Requests from Fortline" panel used a variable (`rows`) that does not exist in the dashboard code; a catch-all hid the error. Reproduced by running the real page code against the real API; no other undefined variables exist in the page scripts | `P.rows()` instead of `rows`; the panel now says "Imports waiting for a truck" (it lists every undelivered import without a truck, not only ones Fortline raised) |
| 13 | The existing UI tests check `legacy/index.html`, so this was never caught | New regression test in `legacy/tests/ui-smoke.test.js` (fails on the old page, passes now) and `scripts/lint_web_scripts.py` (CI step) that fails on undefined variables |
| 14 | Home page still carried template leftovers: a "Look and feel" brand board (colour hex codes and decorative tiles, no function), "(Placeholder text, to be replaced...)", a "More coming soon / your CMS will connect" box, a footer saying "Placeholder name and copy", and a Fleet hint saying data is stored in the browser "for now" | The brand board is replaced by "One journey, two connected systems" (road leg, handoff, ocean and customs, with what is real versus simulated); the CTA now links to the dashboard and Field Guide; placeholder copy removed; the Fleet hint now matches reality (database when signed in, browser only in demo mode). New tests guard against placeholder copy coming back |
| 15 | After a rebuild the browser kept showing the old page (no cache header, so Chrome reused its saved copy) | nginx now sends `Cache-Control: no-cache`, so the browser revalidates on every load |
| 16 | Found by Fortline's scenario runner: `POST /api/jobs` returned **500** (Fortline saw 502) when `eta` was an ISO date-time such as `2026-12-05T10:30:00Z`: the value went into a 16-character date column. Plain dates worked. Also `hs`, `cargo` and `truck_type` had no length checks | `eta` accepts a date or an ISO date-time and stores the date part (`2026-12-05`); invalid values are a 422 with a clear message; the three text fields are checked against their column sizes; any other value the database cannot store is a 422 (`invalid_value`), never a 500. Request schema in the OpenAPI contract is unchanged (validators only). 14 new tests, passing on SQLite and PostgreSQL |
| 17 | No way to connect Fortline on a host without a shell (free tiers cannot run `app.cli`) | `FORTLINE_CLIENT_API_KEY`, `FORTLINE_CLIENT_INBOUND_SECRET`, `FORTLINE_CLIENT_WEBHOOK_SECRET` (+ `FORTLINE_WEBHOOK_URL`, `FORTLINE_WEBHOOK_API_KEY`) create or update the `fortline` API client at start; partial or short values fail loudly; 5 new tests |
| 18 | **Driver mode bug:** every milestone button threw `PLs.render is not a function` after saving, so the screen never refreshed | now calls the real shipments re-render (`PLship`) |
| 19 | **Driver mode bug:** with location sharing on, every GPS fix posted a `truck.departed_pickup` event, flooding Fortline and wrongly saying the truck had departed | a fix is no longer an event; the latest coordinates ride along with the next real milestone |
| 20 | A failed milestone (server unreachable) still changed the screen and said nothing | the step is not recorded or applied, and the driver is told |
| 21 | **New:** hands-free voice updates in Driver mode (see docs/voice.md): confirm-first flow, job read-back, duplicate and negation guards, typed fallback, 44-case evaluation, 54 unit checks, 11 UI checks | `apps/web/voice-core.js` plus a voice panel in the driver screen |

## Verified (real runs in a clean environment)
- Backend: **93 passed on PostgreSQL 16**, 92 passed + 1 skipped on SQLite
- `ruff` and `mypy` clean (33 source files)
- Legacy + UI smoke: 138 checks pass
- Contracts folder identical to the upload

## NOT verified / needs you
1. **Docker was not available to me.** Run `docker compose down && docker compose build --no-cache && docker compose up -d` and check `docker compose ps`.
2. **Contract drift (decision needed).** `contracts/openapi.json` (38 paths, UTF-8 BOM) is older than the code (76 paths: `/api` aliases; optional fields `weight_kg`, `cargo_description` on `JobCreate`; `event_type`, `location`, `note`, `odometer_km` on tracking events). All differences are additive. Regenerate with `python scripts/generate_openapi.py`, add a note to `contracts/CHANGELOG.md`, re-sync Fortline and re-run its contract tests. Until then CI's freshness job will (correctly) fail.
3. **Known limitations** (listed in `docs/field-guide/limitations-and-roadmap.md`): in-memory idempotency store, India validators not enforced on input, worker runs inside the API process, secrets stored in clear text.
4. **Not done here:** deployment, screenshots, demo video, browser check that the Mermaid diagram renders.

## To connect Fortline (same value on both sides)
```bash
# Portline
export FORTLINE_WEBHOOK_API_KEY=<long random value>
export FORTLINE_WEBHOOK_URL=http://host.docker.internal:8002/api/integrations/portline/events
docker compose up -d --build
docker compose exec api python -m app.cli webhook-key --client fortline --key "$FORTLINE_WEBHOOK_API_KEY"
# Fortline .env
PORTLINE_INBOUND_API_KEY=<same value>
```
