# Portline web (Next.js)

Stages 1 and 2 of moving Portline from a single `index.html` to a typed, component-based app.
The current site in `apps/web` is untouched and keeps working.

**Stack:** Next.js (static export), React, TypeScript (strict), Tailwind CSS, TanStack Query,
TanStack Table, Zod, Recharts, Vitest.

## What is ported

| Page | Status |
| --- | --- |
| Shipments (KPIs, search and filters, sortable and paged table, CSV import with validation, undo, reset) | Done |
| Dashboard (KPIs, monthly chart, status donut, regional performance, attention, activity, delivery performance, exceptions) | Done |
| Fleet (vehicle grid, filters, driver, assign / reassign / release with written region override, maintenance, history) | Done |
| Shipment detail (progress, status update with note, vehicle assign and release, notes, history) | Done |
| Imports waiting for a truck, with one-click "Assign truck" (best free truck by type, load and region) | Done |
| Dashboard fleet figures (utilisation, needs a truck, unit status, vehicles in maintenance) | Done |
| Data centre, Impact, Driver mode, Outbox, Field Guide, sign-in, Home page, guided tour | Not yet ported (stay in `apps/web`) |
| Shipment detail: editing fields, document upload, transport compliance checks (container, GSTIN, E-Way Bill) | Not yet ported |
| Fleet: adding or removing vehicles and uploading photos | Not yet ported |

## Data

Shipments are read from and saved to the browser (`localStorage` key `pl-ship`, the same key and shape the
current app uses), so both apps show the same demo data in the same browser. Vehicles are read from and saved to the
`portline-trucks` browser database the current app uses, so both apps show the same fleet and the same
assignments. Uploaded documents are read (never written) from the `portline-docs` database.

The API adapter (`PORTLINE_CONFIG.API_URL`) is **not ported yet**. All reads and writes go through
`src/lib/useShipments.ts`, which is the one file to change when it is.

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

## Deploy on Render (static site)

Create a new static site (do not change `portline-web` until you are happy with it):
root directory `apps/web-next`, build command `npm ci && npm run build`, publish directory `out`.
