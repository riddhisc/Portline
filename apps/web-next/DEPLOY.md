# Deploying apps/web-next on Render

Add this as a **new static site**. Do not change `portline-web` (the current site) until the checks below pass.

## 1. Create the static site

| Setting | Value |
| --- | --- |
| Type | Static Site |
| Repository / branch | `riddhisc/Portline`, `main` |
| Root directory | `apps/web-next` |
| Build command | `npm ci && npm run build && printf 'window.PORTLINE_CONFIG = { API_URL: "%s" };\n' "$API_URL" > out/config.js` |
| Publish directory | `out` |
| Auto-deploy | Off, as for the other services. Use Manual Deploy after each push. |

Environment variable on the new site:

| Key | Value |
| --- | --- |
| `API_URL` | The address of `portline-api`, for example `https://portline-api.onrender.com`. No trailing slash, no path. Leave it empty to run in demo mode. |

The build command writes `out/config.js` from `API_URL`, the same way the current site does, so the address is not stored in git.

## 2. Allow the new site on the API

On `portline-api`, edit the `CORS_ORIGINS` environment variable and **add** the new site's address to the comma-separated list. Keep the existing one:

```
https://portline-web.onrender.com,https://<new-site-name>.onrender.com
```

Origins only: `https://` plus host, no path and no trailing slash. Save and let the API redeploy. Without this step the browser blocks every request and sign-in shows "Could not reach the server".

## 3. Check before switching anyone over

Free Render services sleep. The first request after a sleep can take about a minute, so wait and retry once before assuming something is broken.

1. Open the new site. You should see the sign-in form (API mode), not the demo.
2. Sign in as an ops account. Shipments and Fleet should show the same data as the current site.
3. Open `/shipments` and `/fleet` directly in the address bar and refresh. They must load, not show a 404.
4. Assign a truck to a shipment, release it, and check the current site shows the same result.
5. Import the messy sample on the Data page and confirm the shipments appear on the current site.
6. Sign in as a viewer (or use the demo button, if `DEMO_LOGIN_ENABLED` is on). Every change control should be disabled.
7. Driver page: record one step on a test job and check it in the shipment history.
8. Sign in as admin and open Outbox. Events should be listed.
9. Open the site on a real phone. Check the header menu and that nothing scrolls sideways.
10. Check both light and dark themes on every page. This was not tested before release.

## 4. Known limits

- Proof of delivery is only recorded once the API's virus scan says clean. The demo deployment has scanning off, so the file uploads but the step is refused with an explanation. Test it again once ClamAV is on.
- Voice commands use the browser's own speech recognition (Chrome and Edge on Android and desktop, Safari on iOS). It is not tested on real phones yet, and the browser may send the audio to its own speech service. Typing a command always works. Test it on a real phone before telling drivers to rely on it.
- Nothing here has been tested against the live Render API. Only a local copy of the backend was used.

## 5. Switching over later

Once the checks pass and you are happy, either point your own link or custom domain at the new site, or change `portline-web` to use this root directory and build command. Keep the old `apps/web` folder in git until you are sure you will not go back.
