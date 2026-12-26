# ADR 0007: Move the web client from plain JavaScript to Next.js

Status: accepted. Implementation built; not deployed yet.

## Context
The web client is a single `apps/web/index.html` with plain JavaScript. It works, but it has no type checking, no component
structure, no unit tests of its own (only browser-level checks in `legacy/tests`), and it is harder to change safely and
for other engineers to read than a typical modern front end.

## Decision
Build a replacement in `apps/web-next` using Next.js (static export, so it can stay a Render static site), React, TypeScript in
strict mode, Tailwind, TanStack Query and Table, Zod for validating API data, Recharts, and Vitest. Keep the FastAPI backend and
its contract unchanged. Keep the same look, themes and branding.

- The app runs in **demo mode** (data in the browser) when `API_URL` is empty and in **API mode** (sign-in, server as source of
  truth) when it is set. This matches how the old site behaves.
- `apps/web` stays in place and live until the new site is deployed and checked. Then `portline-web` can be pointed at the new app.

## Consequences
- Every feature of the old site was ported except where noted in `apps/web-next/README.md`. One thing was left out on purpose: the
  "Ocean status from Maritera" box, which showed hard-coded text rather than real data.
- Some behaviour was corrected, not copied. For example, driver steps now send event names and fields the API accepts, and the Impact
  page shows a dash instead of 100% when there are no deliveries.
- Spreadsheet (`.xlsx`) import is not supported, only CSV.
- Two front ends now exist in the repository until the old one is retired. Fixes may need to be made in both until then.

## Not yet verified
Deployment on Render, behaviour against the hosted API, real phones (including voice and proof-of-delivery photos), and a real
Fortline/Maritera delivery.
