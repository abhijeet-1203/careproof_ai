# Architecture

CareProof AI is one FastAPI process serving a REST API (`/api/*`), a WebSocket channel (`/ws`) and
the built React SPA (`frontend/dist`). Data lives in SQLAlchemy models backed by SQLite (swap the
URL to PostgreSQL for production).

```
React SPA (Vite, TS, Tailwind, Recharts)
   │  axios /api  (JWT bearer)            │  WebSocket /ws?token=JWT
   ▼                                      ▼
FastAPI routers ──► service layer ──► SQLAlchemy models ──► SQLite/PostgreSQL
   │                    │
   │                    ├── ml/features.py   (48-feature windows, simulated labels, trend, missingness)
   │                    ├── ml/predict.py    (RF + IsolationForest + SHAP factors + alerts)
   │                    ├── services/careproof_engine.py  (5 pillars, 20 indicators, gates)
   │                    ├── services/early_warning.py     (configurable operational levels)
   │                    ├── services/competency.py        (theory vs validated practical)
   │                    ├── services/reporting.py         (8 report types, PDF + CSV)
   │                    └── devices/simulator.py + adapters.py
   └── realtime/ws_manager.py  (in-process broadcast; safe push from worker threads)
```

## Request lifecycle
1. **Rate limit + security headers middleware** (`app/main.py`): per-IP in-process sliding window
   (600/min general, 30/min auth) → 429 with `Retry-After`; `X-Content-Type-Options`, `X-Frame-Options`,
   `Referrer-Policy`.
2. **Authentication**: `HTTPBearer` JWT (HS256, stdlib HMAC; PBKDF2-SHA256 password hashes). Token
   carries `sub`, `role`, `email`, 12 h TTL.
3. **Authorisation**: `require_roles(...)` per route; `assert_patient_access()` for patient-scoped
   resources (nurse = assigned nurse; caregiver = linked caregiver record); researchers receive
   de-identified names; write endpoints are role-restricted.
4. **Validation**: Pydantic schemas for every body; ad-hoc bounds for vitals; future timestamps rejected.
5. **Audit**: `audit_logs` rows for login/logout, patient/equipment/caregiver/incident changes, alert
   actions, assessments, report generation, settings, user management, simulator control, demo reset.

## Data model (main tables)
`users`, `patients`, `vital_readings`, `caregivers`, `caregiver_training`, `caregiver_assessments`,
`equipment`, `equipment_services`, `care_process_records`, `incidents`, `alerts`, `risk_assessments`,
`careproof_pillars`, `careproof_indicators`, `careproof_assessments`, `outcome_records`,
`research_evidence`, `research_protocol`, `device_configs`, `reports`, `audit_logs`, `system_settings`.

`vital_readings` is the unified observation store for every data source:
`source ∈ {monitoring_record, device_stream, manual, device_api}`, `is_simulated`, `received_at`
(ingestion time) vs `recorded_at` (measurement time → delay detection), `quality_status`,
`quality_flags`, `scenario`, `simulated_label` (simulation rule output only).

## Data sources and modes
- **Static Demo Mode** → `source = monitoring_record` only.
- **Live Monitoring Mode** → `source ∈ {device_stream, manual, device_api}` only.
- The mode context is global in the UI and sent as `?mode=` to the API; both modes use the same
  validation, database, ML, scoring engine and dashboard components.

## Real-time path
Simulator tick (asyncio task → worker thread) → validate → insert `vital_readings` → build 24 h feature
window → RandomForest risk + IsolationForest anomaly + trend + missingness → create alert (deduped by
patient+level in a 30 min window) → store `risk_assessments` (non-normal or every 10th tick) →
`ws_manager.push_threadsafe()` → browser `vital_update` / `alert` / `simulator_state` frames.
Manual observations (`POST /api/patients/{id}/vitals`) and external ingestion
(`POST /api/ingest/observations`) follow the same pipeline and broadcast too.

## Device adapter architecture
`DeviceAdapter` interface with `test_connection()`; implementations: `MockAdapter` (simulator only),
`WebhookAdapter` (documents the ingestion endpoint), `RestApiAdapter` (real HTTP GET only when an
endpoint is configured and tested), `MqttAdapter` (reports `not_configured` without broker/dependency).
`validate_observation()` normalises payloads for the webhook ingestor.
Adapter rows (`device_configs`) carry provider, endpoint, auth type, masked secret, device identifier,
patient mapping, refresh interval, supported parameters, status and last test note.

## Frontend structure
- `src/context/AuthContext.tsx` — token in `localStorage` (`cp_token`), `/auth/me` bootstrap, capabilities.
- `src/context/ModeContext.tsx` — `cp_mode` (demo/live).
- `src/components/Layout.tsx` — navy sidebar (12 sections), mode switch, notification centre, demo banner.
- `src/components/ui.tsx` — cards, stat cards, badges, modal, tabs, empty/error/loading states.
- 15 pages under `src/pages/`; charts via Recharts; client-side actions call the REST API; Monitoring
  opens a WebSocket with the JWT.
- SPA routes fall back to `index.html` via `SPAStaticFiles` in `app/main.py`.

## Failure handling
- Startup `bootstrap()` is idempotent: seed if empty → train if no metadata → baseline assessments if none.
- `/api/health` always reachable; frontend shows error states with retry on failed requests; 401
  clears the token and redirects to `/login`.
- Simulator catches per-tick errors into its event log instead of dying.

## Design decisions
- Single process / single port simplifies deployment and keeps the live preview working on one origin.
- In-process rate limiter is deliberately simple (documented); use a gateway/Redis limiter for multi-worker production.
- The scoring engine reads indicator definitions from the DB, so the standard is data-configurable without code changes.
- Nothing external is required for the static demo; adapters state their status explicitly.
