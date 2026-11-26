# ADR 0001: Strangler Fig Migration from Single-File Legacy App

- **Status:** Accepted
- **Date:** 2026-11-26

## Context
Portline currently exists as a self-contained single-file HTML/CSS/JS application (`legacy/index.html`) backed by `localStorage` and `IndexedDB`, with 121 passing Node characterization tests (`legacy/tests/run.js`). We need to evolve it into a full-stack India port-to-door trucking operations platform (FastAPI + PostgreSQL + Vite/TypeScript) without breaking existing behaviour or losing visual parity.

## Decision
Adopt a **strangler fig migration**:
1. Preserve the original application, its tests, and its 20 baseline screenshots untouched in `legacy/` (tagged `v0-legacy`).
2. Build the new backend (`apps/api`) and frontend (`apps/web`) incrementally across phases P1–P6, keeping `legacy/` runnable as the behavioural oracle.
3. Introduce a `DataAdapter` (`ApiAdapter` + `LocalAdapter`) in Phase 1 so the existing UI runs against PostgreSQL with no visual changes before migrating screens to Vite + TypeScript in Phase 5.

## Why
- Preserves 121 characterization tests as a continuous regression net.
- Lets each phase ship a working, demoable product without a risky "big bang" rewrite.
- Keeps static/offline Demo mode (`LocalAdapter`) viable alongside the full-stack deployment.

## Alternatives Considered
- **Big-bang rewrite in React + FastAPI:** Rejected; high risk of UI regressions, lost business rules, and broken tests mid-migration.
- **Keep mutating `index.html` in place:** Rejected; makes backend integration, TypeScript type safety, and modular testing harder as FDE/AI features grow.
