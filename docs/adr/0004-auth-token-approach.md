# ADR 0004: Authentication & Token Storage Approach

- **Status:** Accepted
- **Date:** 2026-11-26

## Context
Portline requires email + password authentication with Argon2 hashing and roles (`admin`, `ops`, `driver`, `viewer`) while keeping the frontend static and deployable across separate origins.

## Decision
- Hash passwords with `argon2-cffi`.
- Issue short-lived JWT access tokens (15 min default) and longer-lived refresh tokens (7 days default).
- Store the access token in JavaScript memory (`ApiAdapter` closure) and the refresh token in `sessionStorage` (`pl_refresh_token`) so page reloads stay signed in within the tab session without persisting credentials to `localStorage`.

## Why
- Short-lived access tokens limit exposure if leaked.
- Memory + `sessionStorage` avoids `localStorage` persistence and works cleanly across origins without cross-site cookie issues on free-tier hosting.

## Alternatives Considered
- **HttpOnly cookies:** Deferred; requires SameSite=None + Secure + custom domain alignment when frontend and API are on different free-tier domains.
