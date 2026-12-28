# Raheja — TOPFORCE Dashboard

React, Tailwind CSS and Vite frontend demonstration for Mindspace Airoli East (MSA) and Mindspace Gigaplex (MSG).

## Public and local modes

The Vercel URL is a standalone dummy-data frontend. A separate local FastAPI backend now persists dummy accounts, permissions, camera configuration, incidents, approval workflows and audit records in SQLite. It runs only on `127.0.0.1:9030`. See [backend setup and architecture](backend/README.md). The local backend is excluded from Vercel deployment.

## Run the public-style frontend locally

```sh
npm ci
npm run dev
```

## Production build

```sh
npm run build
```

Vercel imports this repository using the Vite framework preset, build command `npm run build`, and output directory `dist`. The included configuration supports SPA navigation. The public demo requires no backend or environment variables.

## Demo features

- Campus/use-case permissions, six dummy login roles, Super Admin user management and browser-local audit.
- Date/time filters in IST, incident sorting, response-age indicators and repeat grouping.
- Sample snapshots, image search by incident metadata, evidence previews and incident drawers with timelines.
- Approval comparison and independent approval/rejection with justification.
- Filtered report previews with selected-column CSV, JSON and printable HTML downloads.
- Simulated camera/health monitoring, hourly summaries and alert/report escalation routing preview.
- Responsive layouts, mobile incident cards, keyboard controls and reduced-motion support.
- TOPFORCE wordmark branding. Saved camera views are intentionally absent.

## Demo limitations

All images and incidents are fictional samples. Each alert uses the same generated photo. Accounts, permissions, actions and audit records use browser storage; they are not shared across users or browsers. Public dummy credentials appear on the login page. Do not enter real passwords or sensitive information.

Live AI detection, camera connections, secure backend authentication, durable audits, email/SMS delivery and background scheduling are not connected. Minute refresh and hourly summaries run while the page is open. Hosting the static frontend on Vercel keeps the demo available when the development computer is off.

## Checks

```sh
node scripts/check-demo-users.mjs
node scripts/check-workflows.mjs
node scripts/check-ui-refinements.mjs
node scripts/check-dashboard.mjs
node scripts/check-demo-experience.mjs
npm run build
```

## Configuration workspace

Configuration follows the Lake Group layout with Cameras & Streams, Use Cases, and Sites tabs, adapted to TOPFORCE's assigned campus/use-case scope. Administrators can add/edit/pause/delete demo cameras, assign multiple use cases, draw normalized ANPR ROI polygons, adjust per-camera thresholds and batch presets, save site locations and campus preferences. Camera Monitor uses the same stored camera records. Preview frames, model thresholds, retention and masking remain demo settings; no stream or model connection is made. RTSP examples use reserved `.invalid` hosts without credentials.

Configuration check:

```sh
node scripts/check-configuration.mjs
```

## Full local application

```powershell
./start-local.ps1
```

Open http://127.0.0.1:9030/ for the database-backed local application, or `/docs` for its API reference. Use the same listed dummy credentials. The backend uses an original implementation informed by architectural references, not a copy of Lake Group code, records or credentials. Live computer-vision models and remote federation remain unconnected.

Additional checks:

```sh
python -m unittest backend.test_api -v
node scripts/check-local-integration.mjs
node scripts/check-page-controls.mjs
```
