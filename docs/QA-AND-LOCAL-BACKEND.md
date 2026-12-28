# Dashboard audit and local backend

## Scope

The current TOPFORCE visual design, summary-card order, campus scopes and dummy data are retained. Saved camera views remain removed. The public Vercel deployment is a static demo; only the separate local application uses the new database-backed API.

## Verified controls

| Area | Verification |
| --- | --- |
| Overview and use cases | Component checks cover both campuses and all 36 in-scope campus/use-case combinations, summary filters, advanced camera filters, removable chips, sorting, grouped repeats and incident drawer navigation. |
| Image Search | Camera/use-case/date/text filter tests; real browser test narrowed 144 records to 8 ANPR records. Evidence images returned HTTP 200 from authenticated local API. |
| Reports | Selected-column report generation, CSV escaping, filtered rows and report tabs; real browser review of report preview, hourly tab and escalation matrix. |
| Camera/Health Monitor | Status filtering, table view and configuration integration. Telemetry is labelled simulated; API/database health is actual. |
| Configuration | Camera create/edit/delete, pause, multiple capabilities, threshold persistence, batch settings, ROI geometry, locations and campus preferences; permission and hidden-capability protection tests. |
| Users | All six role definitions, Super Admin-only writes, duplicate prevention, disabled login, self-demotion/last-admin guards and server session revocation. |
| Approvals | Duplicate-pending prevention, independent approval, scope checks, approved updates, rejected changes and timelines. |
| Site Connections | Replaced the inactive placeholder button with an explicit demo connection test and persisted result/time; it contacts no external site. |
| Audit | Browser-demo audit retained publicly; local audit records use server actor attribution, include login/logout and domain mutations, and filter by campus and role. |

## Fixes made during the audit

- Clamp incident pagination after filters or changed records reduce the page count.
- Search/display/export all assigned camera capabilities instead of only the first.
- Add visible local save/error handling and await API-backed writes before success feedback.
- Avoid duplicate camera creation during an in-progress save and show confirmation progress.
- Keep unassigned camera ROI/configuration fields protected during partial administrative edits.
- Handle malformed stored page preferences without crashing the dashboard.
- Give local initialization and connection failures a retry state; bound API requests to a timeout.
- Separate per-campus escalation configuration and remove invented seed audit history from local backend mode.

## Tests run

`npm run test:ui` runs seven suites, including direct component-control tests. `npm run test:backend` runs six Python API test cases and a live frontend/API integration suite on a temporary database and loopback port 9041. Tests do not modify the installed local database. Production build uses `npm run build`.

Real browser checks used a dedicated tab for local login, summary filtering, image search, report preview, hourly updates and escalation UI. This is not a claim that every button was manually clicked at every viewport. Responsive layouts, mobile card rendering and remaining page controls also have source/component coverage.

## Architectural reference boundary

The supplied Lake Group project plan informed boundaries such as configuration-driven camera capabilities, a separate API, scoped identities, event metadata, evidence retrieval and plugin interfaces. This implementation uses TOPFORCE's own code and fictional fixtures. No Lake Group databases, users, RTSP credentials, real evidence, model weights or federation credentials were copied.

For this local-only installation SQLite replaces the reference plan's PostgreSQL to avoid a separate database service. Camera agents, GPU inference, NVR playback, external notifications and WAN federation remain unconnected and are not presented as operational. The new plugin adapter evaluates supplied demo fixtures only.
