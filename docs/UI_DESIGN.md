# Portline UI design

This document explains how the Portline interface is organised, how colour is used, how the screens behave and which
choices were made for usability. Observations about screens come from the running app; the design-token tables are
generated from the source files.

## 1. Purpose

Portline should let a dispatcher or a reviewer understand a day of road movements at a glance: what is moving, what is late,
which documents are missing, and what to do next.

## 2. Layout and navigation

- **Top navigation bar:** Home, Dashboard, Impact, Shipments, Data centre, an **Operations** menu, and Field Guide.
  The current page is highlighted.
- **Utility actions** in the same bar: **Guided tour**, **Dark mode**, sign out, and, for admins only, **Load demo scenario**.
- **Home** introduces the project with a short explanation and an animated trucks backdrop.
- **Shipments** starts with key figures (active shipments, in transit, need attention, on-time delivery, fleet in use),
  then a file import, filters, and a table.

## 3. Colour system

| Role | How it is used |
| --- | --- |
| Green accent | Brand colour, primary buttons, selected filters, healthy states |
| Orange | Attention: shipments that need action and the text listing missing documents |
| Neutral greys | Panels, borders and secondary text |
| Light and dark themes | A **Dark mode** switch changes the whole interface |

The exact values come from the source and are listed in section 5.

## 4. Interaction logic

- **Sign-in:** a dialog asks for an email and password. Shortcut buttons fill in the local demo accounts. On the hosted demo
  only the **viewer** password is published; the admin and ops passwords are private.
- **Roles:** the admin sees extra controls (loading a demo scenario, resetting data); the viewer can look but not change.
- **Shipment table:** each row shows reference, customer, route, type (import or export), status, ETA and a **next step**.
  Missing documents are spelled out in orange (for example, commercial invoice, packing list, bill of lading).
- **Filters:** All / Import / Export, status chips (ordered, documentation, customs, in transit, out for delivery, held,
  delivered), a text search, a region selector and a **needs attention only** toggle.
- **File import:** a CSV is cleaned automatically (column names, dates, ports, duplicates) and anything unclear is flagged for review.
  **Try a messy sample** lets a visitor see this without preparing a file.
- **Guided tour:** a built-in walkthrough for first-time visitors.

## 5. Design tokens (generated)

_This section was generated from the source files listed in the last column._

### CSS custom properties

| Token | Value | Scope | File |
| --- | --- | --- | --- |
| `--teal` | `#1f4f4d` | `:root` | `apps/web/index.html` |
| `--deep` | `#143836` | `:root` | `apps/web/index.html` |
| `--black` | `#0a1413` | `:root` | `apps/web/index.html` |
| `--mint` | `#5de68f` | `:root` | `apps/web/index.html` |
| `--grey` | `#d5d8dc` | `:root` | `apps/web/index.html` |
| `--paper` | `#eef0f4` | `:root` | `apps/web/index.html` |
| `--orange` | `#f26a1b` | `:root` | `apps/web/index.html` |
| `--bg` | `var(--paper)` | `:root` | `apps/web/index.html` |
| `--ink` | `#143836` | `:root` | `apps/web/index.html` |
| `--muted` | `#4f6664` | `:root` | `apps/web/index.html` |
| `--line` | `#b9c6c4` | `:root` | `apps/web/index.html` |
| `--card` | `#fff` | `:root` | `apps/web/index.html` |
| `--bg` | `#0d1f1e` | `@media (prefers-color-scheme:dark) / :root:not([data-theme="light"])` | `apps/web/index.html` |
| `--ink` | `#e6efee` | `@media (prefers-color-scheme:dark) / :root:not([data-theme="light"])` | `apps/web/index.html` |
| `--muted` | `#93aaa8` | `@media (prefers-color-scheme:dark) / :root:not([data-theme="light"])` | `apps/web/index.html` |
| `--line` | `#2a4a48` | `@media (prefers-color-scheme:dark) / :root:not([data-theme="light"])` | `apps/web/index.html` |
| `--card` | `#143836` | `@media (prefers-color-scheme:dark) / :root:not([data-theme="light"])` | `apps/web/index.html` |
| `--bg` | `#0d1f1e` | `:root[data-theme="dark"]` | `apps/web/index.html` |
| `--ink` | `#e6efee` | `:root[data-theme="dark"]` | `apps/web/index.html` |
| `--muted` | `#93aaa8` | `:root[data-theme="dark"]` | `apps/web/index.html` |
| `--line` | `#2a4a48` | `:root[data-theme="dark"]` | `apps/web/index.html` |
| `--card` | `#143836` | `:root[data-theme="dark"]` | `apps/web/index.html` |
| `--bg` | `#08100f` | `:root:root:root` | `apps/web/index.html` |
| `--ink` | `#e8eeed` | `:root:root:root` | `apps/web/index.html` |
| `--muted` | `#8a9d9b` | `:root:root:root` | `apps/web/index.html` |
| `--line` | `rgba(255,255,255,.09)` | `:root:root:root` | `apps/web/index.html` |
| `--card` | `#0f1918` | `:root:root:root` | `apps/web/index.html` |
| `--panel` | `rgba(9,22,21,.82)` | `:root:root:root` | `apps/web/index.html` |
| `--accent` | `#5de68f` | `:root:root:root` | `apps/web/index.html` |
| `--navbg` | `rgba(8,16,15,.72)` | `:root:root:root` | `apps/web/index.html` |
| `--glow` | `#10302d` | `:root:root:root` | `apps/web/index.html` |
| `--herobg` | `#0a1817` | `:root:root:root` | `apps/web/index.html` |
| `--bg` | `#f2f6f5` | `:root:root:root[data-theme="light"]` | `apps/web/index.html` |
| `--ink` | `#0f2220` | `:root:root:root[data-theme="light"]` | `apps/web/index.html` |
| `--muted` | `#53696a` | `:root:root:root[data-theme="light"]` | `apps/web/index.html` |
| `--line` | `rgba(12,40,38,.13)` | `:root:root:root[data-theme="light"]` | `apps/web/index.html` |
| `--card` | `#fff` | `:root:root:root[data-theme="light"]` | `apps/web/index.html` |
| `--panel` | `rgba(255,255,255,.88)` | `:root:root:root[data-theme="light"]` | `apps/web/index.html` |
| `--accent` | `#12935a` | `:root:root:root[data-theme="light"]` | `apps/web/index.html` |
| `--navbg` | `rgba(255,255,255,.82)` | `:root:root:root[data-theme="light"]` | `apps/web/index.html` |
| `--glow` | `#d9ede6` | `:root:root:root[data-theme="light"]` | `apps/web/index.html` |
| `--herobg` | `#e6efed` | `:root:root:root[data-theme="light"]` | `apps/web/index.html` |
| `--herobg` | `#123936` | `:root:root:root` | `apps/web/index.html` |

### Most-used literal colours

| Colour | Times used |
| --- | --- |
| `#fff` | 25 |
| `#5de68f` | 5 |
| `#2b3232` | 5 |
| `#143836` | 4 |
| `#eef0f4` | 3 |
| `#2a4a48` | 3 |
| `#cfe3e0` | 3 |
| `#8fa3a3` | 3 |
| `#08100f` | 3 |
| `#0a1817` | 3 |
| `#cdd8d7` | 3 |
| `#0a1413` | 2 |

### Fonts

- Web font loaded: **Plus Jakarta Sans**
- `font-family: Inter,system-ui,sans-serif`


## 6. User-friendliness choices

- A guided tour and a messy sample file, so a visitor can see the product working in under a minute.
- Status and attention are shown in words as well as colour.
- Filters match how dispatchers think: type, status, region, and "what needs attention".
- A light and a dark theme.
- A read-only viewer account for reviewers.

## 7. Accessibility and known gaps

- No accessibility conformance level is claimed.
- The sign-in dialog currently offers shortcut buttons that fill local demo credentials; a simpler "explore the demo" entry for reviewers is planned.
- Voice updates in driver mode depend on the browser's speech recognition.
- The layout is designed for desktop first; small screens have not been fully audited.

## Design tokens in the new web app

`apps/web-next` keeps the same palette, typography, light and dark themes and card and border styles. Its tokens live in
`apps/web-next/src/app/globals.css` and `apps/web-next/tailwind.config.ts`. The table above still describes `apps/web/index.html`.
One addition: `--accent-ink` is a slightly darker green (`#0b6e43` in the light theme) used only for green **text**, so it reaches
4.5:1 contrast on light backgrounds. Buttons, fills and charts keep the brand green. Navigation in the new app also has a
menu button on narrow screens, and the Shipments table has numbered pages (10, 20, 50 or 100 rows).
