# TOPFORCE local backend

This is an original implementation for the TOPFORCE dashboard. The Lake Group project plan informed the separation of API, configuration, events, evidence and plugin interfaces. Its source code, site records, camera credentials, model weights and deployment topology were not imported.

## Start

From the repository root in PowerShell:

```powershell
./start-local.ps1
```

Or use your existing Python installation:

```powershell
python -m pip install -r backend/requirements.txt
npm ci
npm run build
python -m uvicorn backend.main:app --host 127.0.0.1 --port 9030
```

- Local dashboard: http://127.0.0.1:9030/
- API documentation: http://127.0.0.1:9030/docs
- Health: http://127.0.0.1:9030/api/health

The public Vercel dashboard remains a standalone browser-storage demo. The local API is bound to loopback. Its default port is part of the frontend's local-mode check. Changing ports requires updating the explicit local-mode setting in `src/backend-client.js`.

## Implemented

- SQLite database with versioned initialization and transactional writes. Users, sessions, sites, cameras, alerts, requests, timeline events, settings, locations and audit records persist locally.
- Password hashes using standard-library scrypt and random salts. Opaque random sessions are stored as hashes, use HTTP-only SameSite cookies and expire after 15 minutes. Public credentials are synthetic demo accounts, not production credentials.
- Server-enforced roles and campus/use-case scope. Only Super Admin creates/edits users. Role/scope changes revoke existing sessions. Five failed credential attempts trigger a one-minute per-username delay.
- Scoped bootstrap for the existing React UI. It carries only records permitted to the current actor. Browser caches are rendering data, not the authorization boundary.
- Camera creation, editing, disabling, deletion, per-camera capabilities, sensitivity presets, cooldown, ANPR polygon validation, locations and preferences. Restricted administrators cannot erase protected settings for unassigned capabilities.
- Incident list, date/time/camera/use-case filters, sort order, image metadata search, exact-ID sample evidence delivery, response acknowledgment and independent approval/rejection with audit attribution.
- CSV/JSON reports with selected columns, hourly summaries, escalation rules and simulated site connection tests.
- Real API/database health plus explicitly simulated camera/resource readings. Backup endpoint uses SQLite's online backup API and checks integrity.
- An original plugin interface and fixture registry for the 22 TOPFORCE use cases. `/api/demo/events` accepts a supplied fictional detection, applies the camera confidence/cooldown settings, stores an idempotent event and exposes it through the local UI after refresh.

All state-changing API calls require `X-Topforce-Client: local-ui`. The frontend sends same-origin requests. The API rejects other hosts and cross-origin writes. Do not expose this development demo or its public test accounts to a network.

## Routes

| Area | Endpoints |
| --- | --- |
| Authentication | `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` |
| UI initialization | `GET /api/bootstrap`, `GET /api/demo-accounts` |
| Configuration mutations | `POST /api/commands` with the documented operation names below |
| Records | `GET /api/sites`, `/api/cameras`, `/api/usecases`, `/api/alerts`, `/api/alerts/{id}` |
| Evidence and search | `GET /api/images`, `/api/evidence/{alert_id}` |
| Reporting | `GET /api/reports`, `/api/hourly` |
| Audit | `GET /api/audit`, `POST /api/audit/activity` |
| Health and adapters | `GET /api/system/health`, `/api/plugins`, `POST /api/demo/events` |
| Backup | `POST /api/admin/backup` |

`/api/commands` accepts `{"op":"cameras.save","payload":{"draft":{...}}}`. Supported operations are `users.save`, `cameras.save`, `cameras.delete`, `cameras.cases`, `cameras.threshold`, `cameras.batch`, `locations.save`, `preferences.save`, `escalation.save`, `connections.test`, `alerts.acknowledge`, `requests.create` and `requests.decide`. The frontend modules provide the payload fields; API tests exercise the contract directly. Mutations return both the result and a refreshed, scoped bootstrap.

Alert/image/report query fields include `site`, `usecase`, `camera`, `period`, `date_from`, `date_to`, `status`, `severity`, `q` and `sort`. Period values are `all`, `today`, `1h`, `24h`, `7d`, `custom`. Dates without timezone offsets are interpreted as IST. Reports accept `columns=id,timestamp,usecase,...` and `format=csv` or `json`.

## Local storage and backup

The database is `backend/data/topforce.db`. Set `TOPFORCE_DB` to a different absolute path for tests or a separate installation. Tests always use temporary databases. Initialization is idempotent and does not erase existing data.

While signed in as Super Admin, `POST /api/admin/backup` creates an integrity-checked backup under `backend/data/backups`. Backups include password hashes and session records and must remain private. For recovery, stop the backend, preserve the current DB, copy the selected backup to the database path and restart. Never copy runtime DBs into Git or a public frontend archive.

`backend/data`, `.venv`, environment files and logs are Git-ignored. The entire backend and local launch scripts are excluded from Vercel uploads through `.vercelignore`.

## Explicit boundaries

The architecture plan is a reference, not a feature-completion contract. This local installation uses SQLite for zero-service setup instead of the plan's PostgreSQL. The API/service layer can later be migrated separately.

No real camera capture, ML inference, face matching, NVR playback, GPU/model server, Windows camera agent, VPN federation, external email/SMS or background report delivery is connected. `/api/plugins` labels all adapters as demo-only; fixture evaluation is not computer vision. Camera preview uses the same fictional sample photo. Retention/masking are saved settings, not active image processing or cleanup jobs. The public site never connects to the local backend.

## Verify

```powershell
python -m unittest backend.test_api -v
node scripts/check-local-integration.mjs
node scripts/check-page-controls.mjs
npm run build
```

API tests cover identity, scope isolation, role denial, session revocation, reports/evidence, approvals, camera configuration, plugin fixtures, persistence and backups. The integration test starts a private temporary database and checks the actual frontend-to-API contract. Control tests cover the 36 campus/use-case combinations and system-page controls without claiming every viewport was manually exercised.
