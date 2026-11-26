# Portline: Import and Export Tracking

Portline is a logistics web app for businesses that import and export goods. It follows every shipment from order to customs to delivery, keeps the paperwork together, shows how operations are performing, and manages the vehicles that carry the goods.

It runs as **one HTML file** with no build step and no backend. Open `index.html` in a browser and it works. Data is stored in the browser.

> **Status:** working portfolio project. Names, sample data and wording are placeholders. See [Known limitations](#known-limitations-and-roadmap).

![Portline home page](docs/screenshots/01-home-dark.png)

## Contents

1. [Quick start](#quick-start)
2. [Feature tour](#feature-tour)
3. [Business rules](#business-rules)
4. [Data model and storage](#data-model-and-storage)
5. [Architecture](#architecture)
6. [Testing](#testing)
7. [Security and privacy](#security-and-privacy)
8. [Accessibility](#accessibility)
9. [Customising](#customising)
10. [Known limitations and roadmap](#known-limitations-and-roadmap)
11. [Project structure](#project-structure)
12. [Third-party software](#third-party-software)

---

## Quick start

**Option 1: open the file.** Double-click `index.html`.

**Option 2: serve it locally.**

```bash
npm start          # or: python3 -m http.server 8080
# then open http://localhost:8080
```

**Run the tests** (Node 18 or newer, nothing to install):

```bash
npm test           # or: node tests/run.js
```

**Internet access is optional but recommended.** The page loads three small things from public CDNs:

| Resource | Used for | Without it |
|---|---|---|
| Google Fonts (Inter, Plus Jakarta Sans) | Typography | Falls back to system fonts |
| Three.js r147 (jsDelivr) | 3D truck scene on the home page and the `.glb` truck viewer | Home page uses the 2D truck animation; `.glb` preview is unavailable |
| SheetJS 0.18.5 (cdnjs) | Reading and writing `.xlsx` files | CSV import and export still work |

---

## Feature tour

### Home page and themes

The home page introduces the product with an animated hero: trucks of five different types drive along four lanes (two lanes go left, two go right). With internet access the trucks are rendered as 3D models with lighting and shadows. Without it, a detailed 2D version is used.

![Home page sections](docs/screenshots/02-home-sections.png)

A **Light mode / Dark mode** switch sits in the top bar. The site opens in the visitor's system theme and remembers their choice.

![Light mode](docs/screenshots/03-home-light.png)

> The screenshots in this README were taken from the running app in headless Chromium with no internet access, so the hero shows the 2D fallback and system fonts are used where Google Fonts would load.

### Dashboard

Every number and chart is calculated from your actual shipments and fleet. Nothing is hardcoded.

![Dashboard](docs/screenshots/04-dashboard.png)

* **Summary tiles:** total, imports, exports, active, delivered, delayed, held, on-time delivery, and fleet utilisation.
* **Type switch:** show all shipments, imports only, or exports only.
* **Imports and exports by month:** last six months. Hover or focus a bar for the exact figure.
* **Shipment status donut:** click a segment or legend item to jump to those shipments in the Shipments tab.
* **Regional performance:** per region, a stacked bar of delivered on time, delivered late, in progress, and overdue or held, with the on-time percentage.
* **Demo history:** a button adds 24 sample shipments over the past six months so the charts have data. It can only be added once.

### Shipments

![Shipments list](docs/screenshots/05-shipments.png)

* Seven statuses: **Ordered, Documentation, Customs, In transit, Out for Delivery, Delivered, Held.**
* Search by ID, customer, cargo, port or route. Filter by type, status, region, or show only shipments that need attention.
* 50 rows per page, so large imports stay fast.
* Each row shows a document counter (for example "Docs 2/4"), the assigned vehicle, and a suggested **next step** such as "Late by 2 days. Tell the customer and check the truck."
* Click a row, or press Enter on it, to open the shipment.

![Search](docs/screenshots/17-shipments-search.png)

### Shipment details

Open any shipment to manage everything about it in one panel.

![Shipment detail panel](docs/screenshots/06-shipment-detail.png)

| Section | What it does |
|---|---|
| **Progress timeline** | Shows how far the shipment has got. A held shipment shows an orange marker at the stage where it was held. |
| **Update status** | Change status with an optional note. Delivered fills in the actual delivery date. |
| **Vehicle** | Assign, change or release a vehicle. Free trucks are listed with a star on those matching the shipment's vehicle type and region. |
| **Documents** | Attach files, see which required documents are missing, preview and download. |
| **Customer, route, cargo** | Editable, with validation (customer required, valid email, numbers not negative, no future delivery date). |
| **Internal notes** | Team-only notes. |
| **History** | A time-stamped log of every change: status, edited fields, notes, vehicle and documents. |

### Documents

Six document types: commercial invoice, packing list, bill of lading, certificate of origin, customs document, and other. A checklist shows each type as **Uploaded**, **Missing**, **Needed** or **Optional**.

![Document preview](docs/screenshots/07-document-preview.png)

* Images and text/CSV files preview inside the app. PDFs preview where the browser allows it. Everything can be downloaded.
* Uploads are validated: allowed types only (PDF, PNG, JPG, WEBP, TXT, CSV, XLSX, DOCX), up to 10 MB each and 25 per shipment. The file's **contents** must match its extension, so a script renamed to `.pdf` is rejected. Empty files and duplicates are rejected too.
* Removing a document needs a second click to confirm.

### Data centre: import

A four-step import that never saves anything until you confirm.

**1. Upload** a CSV or Excel file (up to 15 MB and 50,000 rows), or use the built-in messy sample.

![Import: upload](docs/screenshots/08-data-upload.png)

**2. Match columns.** Columns are detected automatically from many common names ("Goods", "Cargo" and "Description" all map to cargo). You can fix any match by hand.

![Import: column mapping](docs/screenshots/09-data-mapping.png)

**3. Review.** Every row is checked and shaded: ready, warning (amber), duplicate (grey) or error (red), with the reason written beside it. Choose whether to skip duplicates and whether to include rows with warnings. Rows with errors, such as a missing customer, are never imported.

![Import: review](docs/screenshots/10-data-review.png)

**4. Done.** A summary shows what was added and skipped. Your existing shipments are always kept, and **Undo this import** restores the previous data.

![Import: done](docs/screenshots/11-data-done.png)

### Data centre: export

![Export](docs/screenshots/12-data-export.png)

Export all shipments, filtered shipments, or the shipments you tick, as **CSV** or **Excel (.xlsx)**. A **summary report** gives totals and breakdowns by status and region. Spreadsheet formula injection is blocked: cells starting with `=`, `+`, `-` or `@` are neutralised.

### Fleet (under Operations)

Trucks are a supporting view. They live under **Operations > Fleet and vehicles** so the product stays focused on import and export.

![Fleet overview](docs/screenshots/13-fleet-overview.png)

* **Summary:** total, in use, available, in maintenance, assigned, and utilisation.
* **Regions table:** fleet mix, free trucks, open jobs and whether demand is covered.
* **Suggested moves:** which free truck to send where.
* **Active assignments** and **available vehicles by region**.
* Add trucks with a photo or a 3D `.glb` model. A `.glb` opens in a spinning 3D viewer you can drag and zoom.

Open any truck for details:

![Truck assignment and driver](docs/screenshots/15-truck-assignment.png)

![Truck maintenance](docs/screenshots/16-truck-maintenance.png)

* **Assignment:** assign to an open shipment, release, or reassign to another shipment.
* **Driver:** name, phone and licence number.
* **Maintenance:** records of routine service, repair, inspection or tyres, with status, cost and notes.
* **History:** every assignment, release, driver change, maintenance event and status change.

### Mobile

The layout adapts to phones and tablets. Wide tables scroll inside their own box.

| Home | Dashboard | Shipments |
|---|---|---|
| ![Mobile home](docs/screenshots/18-mobile-home.png) | ![Mobile dashboard](docs/screenshots/19-mobile-dashboard.png) | ![Mobile shipments](docs/screenshots/20-mobile-shipments.png) |

---

## Business rules

**Metrics**

| Metric | Definition |
|---|---|
| Active | Shipments not yet Delivered |
| Delayed | Open shipments past their ETA |
| On-time delivery | Delivered on or before the ETA, as a percentage of delivered shipments |
| Fleet utilisation | Trucks in use divided by trucks not in maintenance |
| Delay (days) | For delivered shipments, actual delivery date minus ETA, never below zero |

**Required documents**

| Shipment | Always required | Added from Customs onward |
|---|---|---|
| Import | Commercial invoice, Packing list, Bill of lading | Customs document |
| Export | Commercial invoice, Packing list, Certificate of origin | Customs document |

Missing documents only raise a warning from the **Documentation** stage until delivery. Shipments still at Ordered or already Delivered are not flagged.

**Vehicle assignment**

* A truck can have only one active assignment, and a shipment can have only one truck. Anything that would break this is refused.
* A truck in maintenance cannot be assigned. A truck on a shipment cannot start maintenance until it is released.
* Marking a shipment Delivered releases its truck automatically.
* Reassigning moves a truck to another shipment and unlinks it from the old one.

**Import rules**

* Column names are matched from a list of aliases (for example `Shipment ID`, `Ref`, `Order No`).
* Dates are read as `YYYY-MM-DD`, `DD/MM/YYYY`, `DD-MM-YYYY` or text such as `5 Dec 2026`. Day comes first.
* Ports are normalised (for example `Nhava Sheva` becomes `JNPT`, `Madras` becomes `Chennai`).
* Row classes: **error** (missing customer), **duplicate** (same ID, or same customer, cargo and date), **warning** (unknown port, missing HS code, invalid or missing date, unclear type), otherwise **ready**.

---

## Data model and storage

| Data | Where | Notes |
|---|---|---|
| Shipments | `localStorage` key `pl-ship` | JSON array |
| Pre-import backup | `localStorage` key `pl-ship-backup` | Used by "Undo this import" |
| Theme | `localStorage` key `pl-theme` | `light` or `dark` |
| Trucks, photos, `.glb` models | IndexedDB `portline-trucks` | Includes assignment, driver, maintenance and history |
| Documents | IndexedDB `portline-docs` | File blobs plus metadata |

**Shipment**

```json
{
  "ref": "IMP-1007", "type": "Import", "status": "Customs",
  "cust": "Vega Auto Parts", "contact": "", "email": "", "phone": "",
  "origin": "Nagoya", "dest": "Chennai", "port": "Chennai", "region": "Chennai",
  "cargo": "Engine parts", "hs": "840991", "weight": "", "pkgs": "",
  "truckType": "Box truck", "truckId": "s1", "truckName": "CityBox 12",
  "eta": "2026-11-27", "actual": "", "delay": 0, "heldFrom": null,
  "flags": [], "notes": [{ "t": "ISO time", "txt": "..." }],
  "history": [{ "t": "ISO time", "e": "Status: Ordered → Customs" }]
}
```

**Truck**

```json
{
  "id": "s1", "name": "CityBox 12", "cat": "Box truck", "cap": "6 t",
  "status": "In use", "region": "Mumbai / JNPT",
  "driver": { "name": "", "phone": "", "license": "" },
  "assign": { "ref": "IMP-1007", "at": "ISO time" },
  "maint": [{ "id": "m1", "date": "2026-12-03", "type": "Repair", "status": "Scheduled", "notes": "", "cost": "" }],
  "log": [{ "t": "ISO time", "e": "Assigned to IMP-1007 (Vega Auto Parts)" }]
}
```

**Backward compatibility.** Records saved by earlier versions are upgraded automatically on load: missing fields get defaults, delivered shipments get an actual date worked out from their old delay, and trucks get empty driver, maintenance and history fields. Nothing is deleted.

---

## Architecture

The app is deliberately a single file so it can be opened anywhere. Inside, the scripts are separate modules that talk to each other through a few `window` objects:

```
index.html
 ├─ 1  Hero canvas (2D fallback)
 ├─ 2  Fleet: trucks, assignments, maintenance, 3D/GLB viewer     exposes window.PL
 ├─ 3  Shipments: list, detail panel, vehicle + document hooks    exposes window.PLs
 ├─ 4  Data centre: import wizard, export                         exposes window.PLdc
 ├─ 5  Dashboard: metrics and SVG charts                          exposes window.PLdash
 ├─ 6  Documents: storage, validation, preview, download          exposes window.PLdocs
 ├─ 7  Hero 3D scene (Three.js)
 └─ 8  Accessibility and error handling
```

* `PLs` owns the shipment list (`rows()`, `setRows()`, `link()`, `unlink()`, `log()`).
* `PL` owns trucks (`trucks()`, `assign()`, `release()`, maintenance and driver functions). Delivering a shipment calls `PL.release()`.
* `PLdocs` answers "which documents are missing?" for the shipment list and panel.
* Charts are hand-built SVG, so there is no charting library to load.
* All user text is escaped before it is put on the page.

---

## Testing

```bash
node tests/run.js
```

**121 checks across 9 suites**, all passing at the time of writing:

| Suite | Covers |
|---|---|
| `import-export` | Column detection, duplicates, warnings, keeping existing data, unique IDs, undo, CSV escaping |
| `shipment-details` | Legacy upgrade, hold and release, validation, history, delay recalculation, escaped notes |
| `dashboard` | Every figure checked against the underlying records, type filter, empty state |
| `fleet` | Assignment, double-assignment block, reassign, maintenance rules, driver validation, auto-release |
| `documents` and `documents-attention` | Upload rules, content check, duplicates, removal, missing-document flags |
| `search-a11y` | Search, filters, pagination, save-failure banner, escaping, accessibility markup |
| `scale` | 40,000-row import in under 5 seconds, 50,000-row limit |
| `end-to-end` | Boots all scripts together and runs one workflow across every module |

**Real-browser check.** The screenshots in this README were produced by driving the actual page in Chromium: 17 scripted steps (navigation, theme switch, importing, assigning a truck, uploading documents, adding maintenance, searching, mobile view) with **zero runtime errors**. CSV, report and document downloads were also verified end to end.

**Not covered by automated tests:** the 3D hero and `.glb` viewer (Three.js needs internet), PDF preview rendering, real `.xlsx` files, and screen-reader behaviour.

---

## Security and privacy

* **No data leaves the browser.** There is no server, analytics or tracking.
* All user-supplied text is escaped before display.
* Uploaded files are checked by extension, size and file contents.
* Exports neutralise spreadsheet formula injection.
* An import backup is taken before every import.
* No logins yet, so anyone using the same browser profile sees the same data.

## Accessibility

* Skip-to-content link, labelled navigation, current page marked, and focus moved to the new heading on page change.
* Dialogs trap keyboard focus, close with Esc and return focus to where you were.
* Filter buttons announce their on/off state. Charts have text labels and can be focused for tooltips.
* Visible focus outlines, reduced-motion support, and light and dark themes.
* Form fields have labels, and errors are announced.

---

## Customising

| To change | Where |
|---|---|
| Product name | Search for `Portline` in `index.html` |
| Colours | CSS variables at the top of the `<style>` block (`--mint`, `--teal`, `--accent`) |
| Ports and regions | `PORTS` and `REG` in the shipments and fleet scripts |
| Required documents | `req()` in the documents script |
| Page size, file limits | `PAGE`, `MAXB`, `MAXN` constants |
| Sample data | `seed()` in the shipments script, `SAMPLES` in the fleet script |
| Reset all data | Clear the site's storage in browser developer tools |

---

## Known limitations and roadmap

**Limitations**

* **Browser-only storage.** Shipments and trucks do not sync between devices or people, and clearing browser data deletes them. Use the export to back up.
* **No logins or roles**, so notes and history have no author.
* **Shipments and trucks are stored separately** (`localStorage` and IndexedDB), so clearing only one can leave links out of step.
* Truck suggestions are simple rules (same type, free, same region first), not an optimiser.
* Demo job demand in the fleet view is sample data until real orders are connected.
* Some warning text in light mode may fall slightly below ideal contrast.
* Data centre exports do not yet include document status.
* Single-file code is harder to maintain as it grows.

**Suggested next steps**

1. A backend and database with logins and roles, so a team can share data.
2. Split the file into modules with a build step, once a backend exists.
3. Real vehicle models (`.glb`) and GPS tracking integration.
4. Connect order, accounting and customs systems.
5. AI help for reading invoices and bills of lading and flagging mismatches.
6. Notifications for delays, holds and missing documents.

---

## Project structure

```
portline/
├─ index.html                  The whole application
├─ package.json                npm start / npm test shortcuts
├─ README.md                   This file
├─ tests/
│  ├─ run.js                   Runs every suite
│  └─ *.test.js                9 test suites
└─ docs/
   └─ screenshots/             Images used in this README
```

## Third-party software

| Library | Licence | Use |
|---|---|---|
| [Three.js](https://threejs.org) r147 | MIT | 3D scene and `.glb` viewer |
| [SheetJS](https://sheetjs.com) 0.18.5 | Apache-2.0 | Excel reading and writing |
| [Inter](https://rsms.me/inter/), [Plus Jakarta Sans](https://github.com/tokotype/PlusJakartaSans) | SIL Open Font Licence | Fonts via Google Fonts |

No licence has been chosen for Portline itself. Add one before sharing or reusing the code.
