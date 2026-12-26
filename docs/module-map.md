# Portline Legacy Module Map

> **Historical record of the original app.** It describes `legacy/index.html`, which is also the starting point for `apps/web-next`. See [ADR 0007](adr/0007-web-client-nextjs.md).

Audited from `legacy/index.html` (842 lines) with zero behaviour changes.

## 1. Script Blocks & `window.*` APIs

In addition to 3 tiny inline helpers (head theme bootstrap at L8, `#th` theme toggle at L473, `.ddm a` blur at L641) and 2 CDN `<script src>` groups (Three.js r147 at L365–367, SheetJS 0.18.5 at L642), the application consists of 8 main IIFE script blocks:

| # | Module | Line range | Owns | Exposed `window.*` APIs |
|---|---|---|---|---|
| 1 | **Hero 2D Canvas & Typewriter** | L318–L363 | 4-lane 2D canvas truck animation (`#grid`) and `#tw` typewriter; pauses when `window.__3d` is truthy; respects `prefers-reduced-motion` | Reads `window.__3d` |
| 2 | **Fleet & Hash Router** | L368–L472 | `portline-trucks` IndexedDB, truck CRUD, `.glb` 3D viewer/thumbnailer, driver & maintenance forms, truck assignment/release, hash router (`#home`, `#fleet`, `#shipments`, `#data`, `#dashboard`) | `window.PL`, `window.__sc` |
| 3 | **Hero 3D Scene (Three.js)** | L474–L530 | Orthographic Three.js 3D truck models & shadow grid on `#hh`; hides `#grid` on WebGL success | Sets `window.__3d = true` |
| 4 | **Shipments & Detail Panel** | L531–L640 | `pl-ship` storage, seed/migration, CSV parser, normalisers, `MESSY` sample, shipments list/search/filter/pagination (`#sv`), detail modal (`#sdp`) | `window.PLship`, `window.PLs` |
| 5 | **Data Centre (Import/Export)** | L643–L715 | 4-step CSV/XLSX import wizard, column alias matching, validation/dedupe, undo backup, CSV/XLSX export with formula-injection neutralisation | `window.PLdc` |
| 6 | **Dashboard** | L716–L757 | KPI metrics, 6-month SVG bar chart, status donut, regional stacked bars, tooltips, 24-shipment demo history | `window.PLdash` |
| 7 | **Documents** | L758–L813 | `portline-docs` IndexedDB, file extension/size/magic-bytes (`sniff`) validation, required-document rules, preview modal (`#dpv`), download | `window.PLdocs` |
| 8 | **Accessibility & Error Handling** | L814–L840 | `aria-live` page announcements, skip-link focus, `aria-pressed` sync, modal focus trap & Esc/restore, global `#toast` error banner | — |

### Public `window.*` Functions

- **`window.PL`** (Fleet):
  - `trucks()` — returns in-memory array of truck objects.
  - `assign(ref, id, force)` — assigns truck `id` to shipment `ref` (blocks if delivered, in maintenance, or already assigned unless `force=true`).
  - `release(ref, why)` — releases the truck assigned to shipment `ref`.
  - `releaseTruck(id)` — releases truck `id` from its current assignment.
  - `addMaint(id, r)` — validates and prepends a maintenance record to truck `id`.
  - `setMaint(id, mid, st)` — updates maintenance record `mid` status (`Scheduled` / `In progress` / `Done`) and syncs truck status.
  - `saveDriver(id, name, phone, license)` — validates and saves driver details on truck `id`.
  - `get(id)` — returns truck object by `id`.
  - `mig2(t)` — upgrades legacy truck records with `log`, `maint`, `driver`, `assign` defaults.
- **`window.PLship`**: alias to Shipments `render()`.
- **`window.PLs`** (Shipments):
  - `rows()` — returns in-memory array of shipment objects.
  - `setRows(r)` — migrates, saves to `localStorage`, and re-renders shipments.
  - `link(ref, id, name, why)` — links `truckId`/`truckName` to shipment `ref`, appends history, saves, renders.
  - `unlink(ref, why)` — clears `truckId` on shipment `ref`, appends history, saves, renders.
  - `log(ref, text)` — prepends a history entry to shipment `ref` and saves.
  - `render()` — renders the `#sv` shipments view.
  - `setFilter(status, type)` — sets active status/type filters.
  - `parse(text)` — RFC-4180-style CSV parser returning 2D string array.
  - `pd(v)` — parses `YYYY-MM-DD`, `DD/MM/YYYY`, `DD-MM-YYYY`, or natural date strings to ISO `YYYY-MM-DD`.
  - `np(v)` — normalises port aliases to `JNPT`, `Mundra`, `Chennai`, `Kolkata`, `Delhi ICD`, or `null`.
  - `nt(v)` — normalises vehicle type strings to one of the 6 categories.
  - `ns(v)` — normalises status strings to one of the 7 statuses.
  - `key(h)` — strips non-alphanumerics and lowercases column headers for alias matching.
  - `esc(s)` — HTML-escapes `&`, `<`, `>`, `"`.
  - `fd(d)` — formats `YYYY-MM-DD` as `5 Dec`.
  - `late(o)` — returns days overdue if `status != 'Delivered'` and `eta < today`, else `0`.
  - `mk(a)` — constructs a shipment object from a compact seed tuple.
  - Constants: `A` (column alias map), `PORTS` (port-to-region map), `SC` (status colour map), `MESSY` (sample CSV), `today` (`YYYY-MM-DD`).
  - Test hooks: `_D` (`detail`, `setStatus`, `saveEdit`, `addNote`, `find`), `_V` (`set`).
- **`window.PLdc`** (Data Centre):
  - `PLdc()` — renders `#dcw` (Import / Export tabs).
  - `_T` — test hooks (`S`, `X`, `load`, `validate`, `doImport`, `undo`, `csv`, `tab`, `summary`, `pick`).
- **`window.PLdash`** (Dashboard):
  - `PLdash()` — renders `#dbw` KPIs and SVG charts.
  - `_T` — test hooks (`metrics`, `demo`, `setT`).
- **`window.PLdocs`** (Documents):
  - `init()` — opens `portline-docs` IndexedDB and loads metadata index `D`.
  - `list(ref)` — returns uploaded documents for shipment `ref`.
  - `req(o)` — returns required document kinds for shipment `o` based on `type` and `status`.
  - `missing(o)` — returns missing required kinds when `status` is in `Documentation..Held`.
  - `pill(o)` — returns `Docs X/Y` HTML badge for shipment list rows.
  - `section(o)` — returns Documents HTML section for the shipment detail modal.
  - `_T` — test hooks (`addDoc`, `rmDoc`, `missingAll`, `clean`, `sniff`, `setStore`, `KINDS`).

---

## 2. Module Dependency Graph

- **Fleet (`PL`)** → calls `PLs.rows()`, `PLs.link()`, `PLs.unlink()`; router calls `PLdash()`, `PLship()`, `PLdc()`.
- **Shipments (`PLs`)** → calls `PL.trucks()`, `PL.assign()`, `PL.release()`; calls `PLdocs.missing()`, `PLdocs.pill()`, `PLdocs.section()`.
- **Data Centre (`PLdc`)** → calls `PLs.rows()`, `PLs.setRows()`, `PLs.parse()`, `PLs.key()`, `PLs.A`, `PLs.np()`, `PLs.nt()`, `PLs.ns()`, `PLs.pd()`, `PLs.PORTS`, `PLs.esc()`, `PLs.today`, `PLs.MESSY`.
- **Dashboard (`PLdash`)** → calls `PLs.rows()`, `PLs.setRows()`, `PLs.mk()`, `PLs.late()`, `PLs.setFilter()`, `PLs.PORTS`, `PLs.SC`, `PLs.today`, `PLs.esc()`, and `PL.trucks()`.
- **Documents (`PLdocs`)** → calls `PLs.log()`, `PLs.esc()`, `PLs._D.detail()`, `PLs.render()`.

---

## 3. Storage Keys & IndexedDB Databases

| Store | Key / DB Name | Object Store / KeyPath | Contents |
|---|---|---|---|
| `localStorage` | `pl-ship` | — | JSON array of Shipment objects |
| `localStorage` | `pl-ship-backup` | — | JSON snapshot of `pl-ship` taken before `doImport()` for Undo |
| `localStorage` | `pl-theme` | — | `'light'` or `'dark'` |
| `localStorage` | `pl-seed` | — | `'1'` once initial sample trucks have been seeded |
| IndexedDB | `portline-trucks` (v1) | `t` (`keyPath: 'id'`, no secondary indexes) | Truck objects + photo/GLB `Blob`s + `thumb` data URLs |
| IndexedDB | `portline-docs` (v1) | `d` (`keyPath: 'id'`, no secondary indexes) | Document metadata + `File`/`Blob` |

---

## 4. Exact JSON Data Shapes (Verified from Code)

### Shipment
```json
{
  "ref": "IMP-1007",
  "type": "Import",
  "status": "Customs",
  "cust": "Vega Auto Parts",
  "contact": "",
  "email": "",
  "phone": "",
  "origin": "Nagoya",
  "dest": "Chennai",
  "port": "Chennai",
  "region": "Chennai",
  "cargo": "Engine parts",
  "hs": "840991",
  "weight": "",
  "pkgs": "",
  "truckType": "Box truck",
  "truckId": "s1",
  "truckName": "CityBox 12",
  "eta": "2026-11-27",
  "actual": "",
  "delay": 0,
  "heldFrom": null,
  "flags": [],
  "notes": [{ "t": "2026-11-26T00:00:00.000Z", "txt": "..." }],
  "history": [{ "t": "2026-11-26T00:00:00.000Z", "e": "Status: Ordered → Customs" }]
}
```
*Note:* `truckId` and `truckName` are absent until assigned; `unlink()` sets `truckId = ''` (leaves `truckName` or clears link). `heldFrom` is set when transitioning to `Held` and cleared to `null` when leaving `Held`.

### Truck
```json
{
  "id": "s0",
  "name": "Haul-X 40",
  "cat": "Container truck",
  "cap": "28 t",
  "kind": "img",
  "v2": 1,
  "src": "data:image/svg+xml;utf8,...",
  "make": "Tata Prima",
  "status": "In use",
  "region": "Mumbai / JNPT",
  "job": "JNPT to Pune, 12 containers",
  "sample": 1,
  "driver": { "name": "Ramesh Patil", "phone": "+91 98200 11001", "license": "MH-0120230001" },
  "assign": { "ref": "IMP-1007", "at": "2026-11-26T00:00:00.000Z" },
  "maint": [],
  "log": [{ "t": "2026-11-26T00:00:00.000Z", "e": "Added to fleet" }]
}
```
*Note:* User-uploaded trucks omit `v2`/`src`/`make`/`sample` and store `blob` (`File`) and optional `thumb` (PNG data URL for `.glb`).

### Maintenance Record (inside `truck.maint`)
```json
{
  "id": "m1732600000000",
  "date": "2026-12-03",
  "type": "Routine service",
  "status": "Scheduled",
  "notes": "",
  "cost": ""
}
```

### Document Record (in `portline-docs`)
```json
{
  "id": "doc1732600000000ab12",
  "ref": "IMP-1007",
  "kind": "Commercial invoice",
  "name": "invoice.pdf",
  "size": 102400,
  "mime": "application/pdf",
  "added": "2026-11-26T00:00:00.000Z",
  "blob": "<File/Blob>"
}
```

---

## 5. Business Rules Found in Code

- **Status flow:** `Ordered → Documentation → Customs → In transit → Out for Delivery → Delivered`, plus `Held`.
- **Hold / Release:** Moving to `Held` records `heldFrom` from the previous `SEQ` status; leaving `Held` clears `heldFrom = null`.
- **Delivery & Delay:** Marking `Delivered` fills `actual = today` if empty, calls `PL.release(ref, 'shipment delivered')`, and computes `delay = Math.max(0, days(actual, eta))`. Leaving `Delivered` clears `actual = ''` and `delay = 0`.
- **Shipment edits validation:** `cust` required; `email` must match `^[^@\s]+@[^@\s]+\.[^@\s]+$`; `weight` and `pkgs` must be `>= 0`; `actual <= today`; `Delivered` requires `actual`.
- **Required documents (`PLdocs.req`):**
  - Import: `Commercial invoice`, `Packing list`, `Bill of lading` (+ `Customs document` from `Customs` onward, including `Delivered` and `Held`).
  - Export: `Commercial invoice`, `Packing list`, `Certificate of origin` (+ `Customs document` from `Customs` onward).
  - Missing docs only flag attention (`PLdocs.missing`) when `status` is in `['Documentation', 'Customs', 'In transit', 'Out for Delivery', 'Held']`.
- **Truck assignment:** 1 truck ↔ 1 shipment. Delivered shipments cannot be assigned. `Maintenance` trucks cannot be assigned. `In use` trucks require `force=true` (Reassign) or `Available` status. Starting `In progress` maintenance is blocked while assigned.
- **Import rules:** Max 15 MB, max 50,000 data rows (`a.length <= 50001`). Row classes: `err` (missing `cust`), `dup` (matching `ref` or `cust|cargo|eta`), `warn` (unclear type, unknown port, invalid/missing date, missing HS code), else `ok`.
- **Port normalisation:** `jnpt|nhava|jawahar` → `JNPT`; `mundra` → `Mundra`; `chennai|madras` → `Chennai`; `kolkata|calcutta|haldia` → `Kolkata`; `delhi|icd|tughlak` → `Delhi ICD`.
- **Date parsing:** `YYYY-MM-DD`, `DD/MM/YYYY` (also `.` or `-`, 2-digit year +2000), or `Date` fallback; wizard rejects non-`20xx` years (`d.slice(0,2) != '20'`).
- **Upload validation:** Extensions `pdf, png, jpg, jpeg, webp, txt, csv, xlsx, docx`; max 10 MB (`10 * 1048576`); max 25 docs per shipment; duplicate check on `(name, size, kind)`; magic-bytes `sniff()` (`%PDF`, PNG, JPEG, RIFF/WEBP, PK for xlsx/docx, no NUL bytes in first 1024 bytes for txt/csv).
- **Export safety:** Cells matching `/^[=+\-@\t\r]/` are prefixed with `'`.

---

## 6. External CDN Dependencies & Offline Behaviour

| Resource | Used for | Offline fallback |
|---|---|---|
| Google Fonts (`Inter`, `Plus Jakarta Sans`) | UI typography | System sans-serif fallback |
| Three.js r147 (`three.min.js`, `OrbitControls.js`, `GLTFLoader.js`) | 3D hero scene & `.glb` truck viewer | 2D `#grid` hero fallback; `.glb` preview unavailable |
| SheetJS `0.18.5` (`xlsx.full.min.js`) | `.xlsx` import & export | CSV import/export still works; `.xlsx` disabled with message |

---

## 7. Synchronous Call Sites That Become Async with a Backend (Critical for Phase 1)

Every UI render and cross-module call below currently assumes synchronous in-memory/localStorage reads or writes:
1. `PLs.rows()` — called synchronously by `PLship` (`render()`), `PLdash` (`metrics()`), `PLdc` (`validate()`, `doImport()`, `F()`, `summary()`), and `PL` (`shp()`, `extra()`, `admin()`).
2. `PLs.setRows(r)` — called synchronously by `PLdc.doImport()`, `PLdc.undo()`, and `PLdash.demo()`.
3. `PLs.link()` / `PLs.unlink()` / `PLs.log()` — called synchronously by `PL.assign()`, `PL.release()`, `PLdocs.addDoc()`, `PLdocs.rmDoc()`.
4. `PL.trucks()` / `PL.get(id)` — called synchronously by `PLs` (`trucks()`, `vehicleSec()`), `PLdash` (`metrics()`), and `PL` (`admin()`, `render()`, `open()`).
5. `PL.assign()` / `PL.release()` / `PL.addMaint()` / `PL.setMaint()` / `PL.saveDriver()` — return `{ok, msg}` synchronously to click handlers in `PL` and `PLs`.
6. `PLs._D.setStatus()` / `saveEdit()` / `addNote()` — mutate `rows` and call `save()` + `render()` synchronously.
7. `PLdocs.list(ref)` / `PLdocs.missing(o)` / `PLdocs.pill(o)` / `PLdocs.section(o)` — read synchronously from in-memory `D` index while `addDoc`/`rmDoc` are already `async`.
