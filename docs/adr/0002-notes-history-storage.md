# ADR 0002: Notes, History, and Vehicle Log Storage as JSONB

- **Status:** Accepted
- **Date:** 2026-11-26

## Context
In `legacy/index.html`, each shipment carries `notes: [{t, txt}]` and `history: [{t, e}]` arrays, and each truck carries `log: [{t, e}]` and `assign: {ref, at} | null`. We need to store these in PostgreSQL while keeping the Phase 1 API shape 100% compatible with the legacy UI.

## Decision
Store `notes`, `history`, `flags` on `shipments` and `log`, `assign` on `trucks` as `JSONB` columns (using a SQLAlchemy `JSON().with_variant(JSONB(), "postgresql")` type), while normalizing `drivers`, `maintenance`, `documents`, `customers`, and `audit_log` into relational tables.

## Why
- Preserves exact legacy JSON shapes without extra joins on every list render.
- System-wide compliance auditing lives in the dedicated relational `audit_log` table with `actor_id`, `before`, and `after`.
- Keeps `drivers` and `maintenance` relational so Phase 2+ compliance rules can query expiries directly with SQL.

## Alternatives Considered
- **Separate `shipment_notes` and `shipment_history` tables:** Rejected for Phase 1 because it adds join/serialization overhead for append-only UI timeline entries that are never queried independently.
