# Portline Legacy Behaviour Checklist

> **Historical checklist for the original app.** `apps/web-next` is a port of the same app and has its own tests, but it was not checked line by line against this list. See [ADR 0007](adr/0007-web-client-nextjs.md).

40 user-visible behaviours from `legacy/index.html` that must remain true after migration.

## Home & Themes
1. **Given** a visitor opens the app, **When** no `pl-theme` is saved, **Then** the theme matches the system `prefers-color-scheme` (`light` or `dark`).
2. **Given** the visitor clicks the theme toggle (`#th`), **When** in dark mode, **Then** the UI switches to light mode, updates the button label to "Dark mode", and persists `pl-theme`.
3. **Given** the visitor is on Home, **When** WebGL/Three.js is unavailable, **Then** the 2D canvas truck animation (`#grid`) renders smoothly.
4. **Given** `prefers-reduced-motion: reduce` is enabled, **When** viewing Home, **Then** trucks stay stationary and the full tagline displays immediately without typewriter animation.

## Dashboard
5. **Given** seeded shipments exist, **When** opening `#dashboard`, **Then** all 9 KPI tiles (total, imports, exports, active, delivered, delayed, held, on-time %, fleet utilisation) match the underlying records.
6. **Given** the Dashboard type filter, **When** selecting `Imports` or `Exports`, **Then** all KPIs and charts recalculate for that shipment type only.
7. **Given** the 6-month bar chart or regional bars, **When** hovering or focusing a bar, **Then** a tooltip displays the exact count and label.
8. **Given** the status donut or legend, **When** clicking or pressing Enter on a status segment, **Then** the app navigates to `#shipments` filtered to that status.
9. **Given** no demo history has been added yet, **When** clicking "Add 24 demo shipments", **Then** 24 historical shipments are added once and the button is replaced by "Demo history is included."
10. **Given** zero shipments exist, **When** opening `#dashboard`, **Then** an empty-state card is shown instead of broken charts.

## Shipments List, Search & Filters
11. **Given** `#shipments` is open, **When** filtering by type (`All`/`Import`/`Export`), status, or region, **Then** the table updates immediately and resets to page 1.
12. **Given** the search input (`#shq`), **When** typing a ref, customer, cargo, port, origin, or destination, **Then** matching rows filter after a short debounce without losing input focus.
13. **Given** "Needs attention only" is toggled on, **When** viewing shipments, **Then** only open shipments that are Held, overdue, flagged, or missing required documents are shown.
14. **Given** more than 50 shipments match, **When** viewing `#shipments`, **Then** rows are paginated at 50 per page with working Previous/Next controls.
15. **Given** a shipment row is clicked or activated with Enter/Space, **When** in `#shipments`, **Then** the shipment detail modal (`#sdp`) opens.

## Shipment Detail Panel
16. **Given** the detail modal is open, **When** changing status to `Held`, **Then** `heldFrom` records the prior stage and an orange marker appears on the progress timeline.
17. **Given** a shipment with an assigned truck, **When** status is changed to `Delivered`, **Then** `actual` defaults to today, `delay` is calculated, and the truck is automatically released.
18. **Given** invalid edits (empty customer, bad email, negative weight/packages, future `actual` date), **When** clicking "Save changes", **Then** an error message is shown and no invalid data is saved.
19. **Given** a valid internal note is submitted, **When** clicking "Add note", **Then** the note appears escaped in the notes list and a "Note added" entry is prepended to History.

## Documents
20. **Given** an Import shipment at `Documentation` or later, **When** Commercial invoice, Packing list, or Bill of lading is missing, **Then** the row shows `Docs X/Y` in amber and the shipment is flagged as needing attention.
21. **Given** a shipment at `Ordered` or `Delivered`, **When** required documents are missing, **Then** it is not flagged as needing attention.
22. **Given** a valid PDF/PNG/JPG/WEBP/TXT/CSV/XLSX/DOCX under 10 MB, **When** uploaded to a shipment, **Then** it appears as `Uploaded` and logs `Document added` in history.
23. **Given** a file whose contents do not match its extension (e.g. text renamed to `.pdf`), **When** uploaded, **Then** it is rejected with a content-mismatch error.
24. **Given** an empty file, duplicate `(name, size, kind)`, or 26th document on a shipment, **When** uploaded, **Then** it is rejected with a clear message.
25. **Given** an uploaded image, text, CSV, or PDF, **When** clicking `Preview`, **Then** the preview modal (`#dpv`) opens; clicking `Remove` requires a second click ("Confirm remove") to delete.

## Data Centre (Import & Export)
26. **Given** Step 1 of Import, **When** clicking "Use the messy sample" or uploading a CSV/XLSX, **Then** headers are auto-matched to fields and Step 2 opens.
27. **Given** Step 2, **When** Customer is unmapped and "Check my data" is clicked, **Then** an error blocks proceeding until Customer is mapped.
28. **Given** Step 3 (Review), **When** rows are validated, **Then** each row is classified as ready, warning (unknown port, invalid/missing date, missing HS, unclear type), duplicate, or error (missing customer).
29. **Given** Step 4 (Done), **When** clicking "Undo this import", **Then** the pre-import shipments are restored.
30. **Given** Export tab, **When** exporting CSV or XLSX (all, filtered, selected, or summary report), **Then** cells starting with `=`, `+`, `-`, `@`, tab, or CR are prefixed with `'`.

## Fleet, Driver & Maintenance
31. **Given** `#fleet` is open, **When** filtering by truck type or status chip, **Then** the fleet grid updates and KPIs/regions/suggested moves reflect the fleet.
32. **Given** an `Available` truck and an open shipment, **When** assigning the truck, **Then** both truck and shipment link together and log the assignment.
33. **Given** a truck already assigned to another shipment, **When** attempting normal assign, **Then** it is blocked; **When** using Reassign, **Then** the old shipment is unlinked and the new one linked.
34. **Given** a truck is `In use`, **When** attempting to start `In progress` maintenance, **Then** it is blocked until the truck is released.
35. **Given** valid driver details (phone format, length limits), **When** saving driver info, **Then** it persists and logs driver name changes.

## Mobile & Accessibility
36. **Given** a narrow mobile viewport (360 px), **When** viewing Dashboard, Shipments, or Fleet, **Then** wide tables scroll horizontally inside `.scr` without breaking page layout.
37. **Given** keyboard navigation, **When** clicking the Skip link, **Then** focus moves to the active view's `<h2>` heading.
38. **Given** hash navigation between views, **When** the route changes, **Then** `aria-live` announces the page name and `aria-current="page"` updates on the active nav link.
39. **Given** an open modal (`.ov`), **When** pressing `Tab` / `Shift+Tab`, **Then** focus stays trapped inside the modal; pressing `Esc` closes it and restores focus to the trigger.
40. **Given** filter chips (`.fc`, `.chip`), **When** toggled, **Then** `aria-pressed` updates between `"true"` and `"false"`.
