CURRENT_PHASE: P0

## Done
- **Phase 0 (Audit & Freeze):**
  - Initialized Git repo, added `.gitignore` and `.cursor/rules/phase-lock.mdc`.
  - Created target monorepo layout (`apps/web`, `apps/api`, `packages/api-types`, `legacy`, `data/synthetic`, `docs/adr`, `docs/field-guide`, `docs/screenshots`).
  - Preserved original app (`index.html`, `tests/`, `package.json`, `README.md`, `docs/screenshots/`) unchanged in `legacy/` and tagged `v0-legacy`.
  - Wrote [docs/module-map.md](docs/module-map.md) (8 main script blocks, `window.*` APIs, storage keys/IDB stores, exact JSON shapes, business rules, CDN deps, sync-to-async call sites).
  - Wrote [docs/legacy-behaviour.md](docs/legacy-behaviour.md) (40 Given/When/Then user-visible behaviours).
  - Wrote [docs/adr/0001-strangler-migration.md](docs/adr/0001-strangler-migration.md).
  - Verified legacy test suite from `legacy/`:
    ```
    ok    dashboard.test.js                 16 passed
    ok    documents-attention.test.js       2 passed
    ok    documents.test.js                 22 passed
    ok    end-to-end.test.js                17 passed
    ok    fleet.test.js                     20 passed
    ok    import-export.test.js             10 passed
    ok    scale.test.js                     3 passed
    ok    search-a11y.test.js               20 passed
    ok    shipment-details.test.js          11 passed

    121 checks across 9 suites: all passing
    ```

## Not Done / Skipped
- `legacy/tools/baseline.mjs` (Playwright capture) was skipped because Playwright is not installed in this environment; the 19 existing screenshots in `legacy/docs/screenshots/` serve as the visual baseline.

## How to Run
- Legacy app: open `legacy/index.html` or run `python -m http.server 8080` inside `legacy/`.
- Legacy tests: `node tests/run.js` inside `legacy/`.

## Known Issues
- None for Phase 0.
