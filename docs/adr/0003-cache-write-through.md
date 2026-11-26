# ADR 0003: Frontend Cache with Write-Through DataAdapter

- **Status:** Accepted
- **Date:** 2026-11-26

## Context
The legacy UI reads `PLs.rows()`, `PL.trucks()`, and `PLdocs.list(ref)` synchronously inside render loops (`Dashboard`, `Shipments`, `Fleet`, `Data centre`). Rewriting every caller to `async/await` in Phase 1 would risk breaking the 121 legacy behaviours before the TypeScript/React migration in Phase 5.

## Decision
Introduce `window.PLData` with `LocalAdapter` and `ApiAdapter`. In API mode, `PLData.init()` fetches shipments, trucks, and document metadata into an in-memory cache before rendering. Synchronous readers continue reading from memory; mutations update memory immediately, send the API request in the background, and roll back + trigger `#toast` if the API rejects the write.

## Why
- Zero visual or structural change to `apps/web/index.html` in Phase 1.
- Immediate optimistic responsiveness with safe rollback on network or permission errors.
- Cleanly replaced by TanStack Query in Phase 5.

## Alternatives Considered
- **Full async rewrite of `index.html`:** Rejected; high churn on vanilla JS IIFEs that will be migrated to React/TanStack Query in Phase 5.
