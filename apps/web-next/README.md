# Portline web (Next.js)

Stages 1 to 9 of moving Portline from a single `index.html` to a typed, component-based app.
The current site in `apps/web` is untouched and keeps working.

**Stack:** Next.js (static export), React, TypeScript (strict), Tailwind CSS, TanStack Query,
TanStack Table, Zod, Recharts, Vitest.

## What is ported

| Page | Status |
| --- | --- |
| Shipments (KPIs, search and filters, sortable and paged table, CSV import with validation, undo, reset) | Done |
| Dashboard (KPIs, monthly chart, status donut, regional performance, attention, activity, delivery performance, exceptions) | Done |
| Fleet (vehicle grid, filters, driver, assign / reassign / release with written region override, maintenance, history; long lists load 24 vehicles at a time) | Done |
| Shipment detail (progress, status update with note, vehicle assign and release, notes, history) | Done |
| Imports waiting for a truck, with one-click "Assign truck" (best free truck by type, load and region) | Done |
| Dashboard fleet figures (utilisation, needs a truck, unit status, vehicles in maintenance) | Done |
| Sign-in and live API connection (see below) | Done |
| Data centre: CSV import (upload, preview, column matching, review with warnings, errors and duplicates, undo in demo mode) and CSV export (all, filtered, selected, summary report) | Done. Excel (.xlsx) files are not read or written |
| Impact (on-time rate, fleet utilisation, corridors, fleet readiness, all counted from records; shows a dash instead of 100% when nothing is delivered) | Done |
| Driver mode (pick a job, one-tap steps, share location with the next step, proof-of-delivery upload, recent steps). Voice commands (speak or type, always confirm first) | Done |
| Field Guide (8 chapters, glossary search, corridor chart; text reviewed so it makes no cost figures or integration claims that are not verified) | Done |
| Outbox (admin only, API mode: list by status, send waiting events, send an event again, add missing details to held events, with the server's reason when it refuses) | Done, including adding missing required details to a held event |
| Home page (at `/`) and a guided tour (step-by-step walkthrough from the header or Home; it does not highlight page elements like the old tour) | Done |
| Voice commands in Driver mode | Done (`lib/voice.ts`, `components/VoicePanel.tsx`) |
| Shipment detail: editing fields, document upload, transport compliance checks (container, GSTIN, E-Way Bill) | Not yet ported |
| Fleet: adding or removing vehicles and uploading photos | Not yet ported |

## Data

Shipments are read from and saved to the browser (`localStorage` key `pl-ship`, the same key and shape the
current app uses), so both apps show the same demo data in the same browser. Vehicles are read from and saved to the
`portline-trucks` browser database the current app uses, so both apps show the same fleet and the same
assignments. Uploaded documents are read (never written) from the `portline-docs` database.

### Demo mode and API mode

`public/config.js` holds `window.PORTLINE_CONFIG = { API_URL: "" }`. It is read at run time, so changing it needs
no rebuild.

- **Empty `API_URL` (default): demo mode.** Data lives in this browser as described above. No sign-in, no server.
- **`API_URL` set to the Portline API address: API mode.** The app shows a sign-in form first. The server is the
  source of truth: every assign, release, status, note, driver, maintenance and CSV import is sent to the API,
  which enforces the rules, and the lists are refetched afterwards. Accounts with the `viewer` or `driver` role
  can read everything but every control that changes data is disabled (the API also refuses with 403).
  "Reset demo data", "Add demo shipments" and "Undo import" are hidden because they only make sense in the browser.
  The sign-in form offers a read-only demo button only when the API reports `demo_login: true`.

Tokens: the access token is kept in memory and the refresh token in `sessionStorage` (`pl_refresh_token`), the same
as the current app. Every write carries an `Idempotency-Key`.

To use it: set `API_URL` in `config.js` and add this site's address to the API's `CORS_ORIGINS` setting. Without
that the browser blocks the requests and you will see "Could not reach the server".
Not yet tested against the live Render API, only against a local copy of the backend.

The assignment rules (vehicle type, load against rated capacity, region with a written reason of 10+ characters to
override) mirror the current app and live in `src/lib/fleet.ts` as pure functions with unit tests.

The old shipment panel shows an "Ocean status from Maritera" box with a fixed customs number and vessel name.
That text is hard-coded, not real data, so it was deliberately not ported. Show Maritera status here only once it
comes from the real integration.

## Run

```
npm install
npm run dev        # http://localhost:3000
npm run typecheck
npm test
npm run build      # static site in ./out
```

## Deploy on Render

See [DEPLOY.md](DEPLOY.md) for the settings, the `CORS_ORIGINS` change on the API, and the checks to run before switching over.
