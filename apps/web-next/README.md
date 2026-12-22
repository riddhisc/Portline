# Portline web (Next.js)

Stage 1 of moving Portline from a single `index.html` to a typed, component-based app.
The current site in `apps/web` is untouched and keeps working.

**Stack:** Next.js (static export), React, TypeScript (strict), Tailwind CSS, TanStack Query,
TanStack Table, Zod, Recharts, Vitest.

## What is ported

| Page | Status |
| --- | --- |
| Shipments (KPIs, search and filters, sortable and paged table, CSV import with validation, undo, reset) | Done |
| Dashboard (KPIs, monthly chart, status donut, regional performance, attention, activity, delivery performance, exceptions) | Done |
| Fleet, Data centre, Impact, Driver mode, Outbox, Field Guide, shipment detail, sign-in | Not yet ported (stay in `apps/web`) |
| Home page, guided tour | Not yet ported |

## Data

Shipments are read from and saved to the browser (`localStorage` key `pl-ship`, the same key and shape the
current app uses), so both apps show the same demo data in the same browser. Uploaded documents are read
(never written) from the `portline-docs` IndexedDB database the current app creates.

The API adapter (`PORTLINE_CONFIG.API_URL`) is **not ported yet**. All reads and writes go through
`src/lib/useShipments.ts`, which is the one file to change when it is.

Not ported yet, so these parts of the old Shipments page are missing here: truck assignment, the "pending
pickup requests from Maritera" panel, and the shipment detail view.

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
