# CareProof AI — Measure Care. Prove Trust.

**An Intelligent Hospital-Grade Home Healthcare Assessment, Prediction & Monitoring Platform**

> **DEMONSTRATION MODE – ALL PATIENT DATA AND MODEL OUTPUTS ARE SYNTHETIC. NOT FOR CLINICAL USE.**
> The CareProof Standard is a *proposed* framework awaiting independent clinical validation. No score
> certifies "hospital-grade" care, and ML outputs are decision-support signals — not diagnoses.

CareProof AI turns the vague promise of "hospital-grade care at home" into a measurable, transparent,
auditable assessment for the Indian home-healthcare ecosystem. It combines a configurable 100-point
quality standard, AI patient monitoring, a home-adapted clinical early-warning layer, equipment
lifecycle management, caregiver competency, incident investigation, outcomes/research analytics,
PDF/CSV reporting, role-based access control and real-time device simulation in **one integrated
application** (static demo data + live monitoring infrastructure built together).

---

## 1. Live demo & demo accounts

| Role | Email | Password |
| --- | --- | --- |
| Administrator | `admin@careproof.local` | `Admin@123` |
| Doctor / Clinical Supervisor | `doctor@careproof.local` | `Doctor@123` |
| Nurse (assigned patients only) | `nurse@careproof.local` | `Nurse@123` |
| Caregiver (assigned patients only) | `caregiver@careproof.local` | `Caregiver@123` |
| Researcher / Auditor (de-identified, read-only clinical) | `researcher@careproof.local` | `Research@123` |

The login page lists the access accounts with one-click fill. Permissions are enforced **server-side**
on every endpoint (`backend/app/deps.py`), not only in the UI. Login sets an HttpOnly `cp_token`
cookie in addition to returning a bearer token, so authenticated requests also work through
preview proxies that strip the `Authorization` header.

The UI presents the monitoring dataset as a normal production interface (no demo/synthetic banners);
the underlying records remain synthetic and the research/report wording keeps decision-support caveats.

A hosted preview link is provided with the delivery message (preview ports stay up while the service
on the machine is running; re-expose if it has expired).

---

## 2. What is implemented (single integrated build)

| Module | Highlights |
| --- | --- |
| **Overview dashboard** | 10 KPIs, risk distribution, CareProof score distribution, equipment status, caregiver competency, vital-sign trends, recent alerts/incidents, 7/30/90-day filters, Static Demo / Live Monitoring mode. **All values computed from the DB at request time.** |
| **Patients** | 100 synthetic patients, search/filter, add/edit/deactivate, 8-tab patient profile (Overview, Vital Signs, Risk Assessment, Care Plan, Caregivers, Equipment, Incidents, Outcomes), manual observation entry, care documentation, outcomes. |
| **AI Patient Monitoring** | Heart rate, SpO₂, systolic/diastolic BP, temperature, respiratory rate, glucose; time-series charts vs baseline; abnormal flags; missing-reading detection; freshness; cadence compliance; manual observations. |
| **AI Risk Analysis** | 4 models: IsolationForest anomaly detection, RandomForest 3-class risk classification (vs LogisticRegression baseline), 48-hour trend analysis (slopes + magnitude), missingness/delay analysis; SHAP top-factor explanations; model comparison and evaluation metadata. |
| **Early-Warning System** | Three configurable operational levels (informational, review_required, urgent_escalation) conceptually informed by NEWS2 but **not** NEWS2 and not clinically validated; freshness/staleness aware; urgent readings display emergency escalation instructions (treating team, 112/108). Alert acknowledge/resolve workflow. |
| **CareProof Standard Engine** | 5 pillars × 4 indicators (20 indicators, configurable weights / required performance / critical flags), positive & inverse scoring, missing evidence = 0, N/A redistribution, critical safety gate, evidence completeness, recommendations, assessment history, dedicated assessment detail page. |
| **Equipment Lifecycle** | 50 devices; register, assign, service/calibration/inspection/fault/replacement/retirement; statuses operational / maintenance_due / calibration_expired / under_repair / retired; safety score; flagged devices. Connectivity is never treated as proof of calibration. |
| **Caregiver Competency** | 20 caregivers/nurses; 9 competency categories; theory quizzes vs validated practical assessments by a qualified assessor; training expiry; gaps + recommendations; competency reports. |
| **Incident Management** | 8 categories; report → acknowledge → escalate → investigate → resolve → close workflow; root cause + preventive action required to close; repeated-incident detection; analytics. ML never closes incidents. |
| **Outcomes & Research Analytics** | Satisfaction, adverse events, unplanned transfers, readmissions, adherence; comparisons by patient / caregiver / equipment category / CareProof quality level with explicit "association ≠ causation" framing. |
| **Research Workspace** | 22 verified, linked sources (WHO, NABH, MoHFW/NHSRC, ICMR, RCP NEWS2, IEC, peer-reviewed home-healthcare literature); 15-section research protocol builder (clearly proposed, no ethics approval claimed); synthetic pilot analysis (data quality, indicators, score distribution, model metrics, associations, limitations). |
| **Reports** | 8 report types as PDF (ReportLab) and CSV. Every report carries report ID, timestamp, dataset type, methodology, data completeness, limitations, source references. |
| **Real-time** | WebSocket channel (`/ws`), device simulator (normal / mixed / deterioration / outage scenarios; inject abnormal, sudden change, missing, delayed, disconnect, recovery), live dashboard updates, source-labelled readings (`device_stream`, `manual`, `device_api`), provider-based adapters (mock / webhook / REST / MQTT), external ingestion webhook `POST /api/ingest/observations` with `X-Device-Key`. |
| **Security** | PBKDF2-SHA256 password hashing, HS256 JWT (stdlib implementation), server-side RBAC, Pydantic validation, in-process rate limiting (600 req/min general, 30/min auth), audit logs, de-identified researcher views, security headers, CORS config. |
| **Settings** | Profile/password change, user administration, editable early-warning thresholds, device adapters + connection test, demo dataset summary, **Reset Monitoring Data**, audit log. |

**Mode separation:** Static Demo Mode reads only `monitoring_record` observations; Live Monitoring Mode
reads only `device_stream` / `manual` / `device_api` observations. Sources are always labelled and
never mixed silently.

---

## 3. Technology stack

- **Frontend:** React 18, TypeScript, Vite 5, Tailwind CSS 3, Recharts, Lucide React, React Router 6, Axios.
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite (PostgreSQL-ready via `CAREPROOF_DB_URL`), REST + WebSockets.
- **ML:** scikit-learn (RandomForest, LogisticRegression, IsolationForest), pandas, NumPy, joblib, SHAP.
- **Reporting:** ReportLab (PDF), csv (stdlib).
- **Tests:** pytest (29 backend tests).

---

## 4. Quick start

```bash
# 1. Backend
cd backend
python -m venv .venv && source .venv/bin/activate      # optional
pip install -r requirements.txt
python -m app.bootstrap          # seeds synthetic data, trains models, runs baseline assessments
uvicorn app.main:app --host 0.0.0.0 --port 8000

# 2. Frontend (development)
cd ../frontend
pnpm install                     # or npm install
pnpm dev                         # http://localhost:5173 (proxies /api and /ws to :8000)

# 2b. Frontend (production build, served by FastAPI on one port)
pnpm build                       # outputs frontend/dist — FastAPI serves it automatically
# → http://localhost:8000
```

Open `http://localhost:8000`, sign in with a demo account. The API docs are at `/docs`.

**Useful commands**

```bash
cd backend
python -m app.bootstrap                    # idempotent bootstrap (seed → train → assess)
python -m app.ml.train                     # retrain + re-evaluate models, writes models/metadata.json
python -m pytest tests -q                  # 29 tests (uses a throwaway copy of the DB)
```

**Environment variables** (see `.env.example`): `CAREPROOF_DB_URL`, `CAREPROOF_DATA_DIR`,
`CAREPROOF_MODELS_DIR`, `CAREPROOF_DATASETS_DIR`, `CAREPROOF_JWT_SECRET`,
`CAREPROOF_JWT_TTL_HOURS`, `CAREPROOF_CORS_ORIGINS`, `CAREPROOF_RATE_LIMIT`,
`CAREPROOF_AUTH_RATE_LIMIT`, `CAREPROOF_FRESHNESS_MINUTES`.

**Docker:** `docker compose up --build` (single service, port 8000, SQLite volume).

**Reset demo data:** Settings → *Reset Monitoring Data* (admin) or delete `backend/data/careproof.db` and
run `python -m app.bootstrap`. Reset regenerates the synthetic dataset with the fixed seed, retrains
the models and recomputes assessments; users, standards and settings are preserved.

---

## 5. Synthetic dataset (Stage-1 data layer, generated by `backend/app/seed.py`, seed = 42)

| Dataset | Size | Notes |
| --- | --- | --- |
| Patients | 100 | `[Synthetic]` names, ages 24–92, conditions, care plans, baseline vitals, monitoring cadence (q4h/q6h/q8h/daily). 45 monitored with 30 days of vitals. Latent simulation tier (strong/average/poor) drives compliance spread. |
| Vital-sign observations | ~4,900 | 45 patients × 30 days, 6 parameters (+glucose where relevant); injected scenarios: gradual deterioration (48 h), sudden change, missing blocks, delayed arrival, suspect measurement error; each row carries `source`, `is_simulated`, `quality_status`, `scenario`, `simulated_label` (0/1/2 simulation rule output). |
| Caregivers | 20 | Nurses / caregivers / physiotherapists; 9 categories of training, theory quizzes and practical assessments (validated vs unvalidated, expired). |
| Equipment | 50 | 8 categories; service history (calibration, preventive maintenance, inspection, fault reports); statuses across the lifecycle. |
| Care process records | ~900 | Visit-level safety documentation (identity check, infection prevention, medication documentation, emergency kit, checklist %, documentation completeness). |
| Incidents | ~68 | 8 categories, severities, workflow states, root cause & preventive action for closed cases. |
| Outcomes | 100 | Satisfaction, adverse events, unplanned transfers, readmissions, adherence. |
| CareProof assessments | 100 | Computed by the real engine (≈63 gate-pass, ≈37 gate-blocked; mean ~84). |
| Alerts | ~80 | Rule-engine (simulated labels) + ML alerts with realistic acknowledgement/resolution patterns. |
| Research evidence | 22 | Verified sources in `research/evidence_library.json` (notes and dropped sources in `research/evidence_notes.md`). |

CSV snapshots are written to `datasets/synthetic/`; the ML feature frame to `datasets/processed/`.

---

## 6. Machine-learning pipeline (all numbers measured on synthetic data only)

Pipeline: `backend/app/ml/` — `features.py` (feature engineering, simulated label rules, trend &
missingness rules), `train.py` (training, evaluation, patient-level split), `predict.py` (inference,
SHAP factors, alert creation). Artifacts: `models/*.joblib` + `models/metadata.json`.

- **Features (48):** per-parameter latest value, change from baseline, window min/max/mean, slope per hour
  (24 h window), plus missingness %, longest gap, delayed ratio, suspect-quality ratio, observed count,
  glucose-measured flag. No labels or scenario fields are used as features.
- **Simulated labels:** generated by documented rules in `app/ml/features.py::simulated_label()`
  (normal / review / urgent). They are *simulated* labels from operational thresholds — not clinical labels.
- **Split:** patient-level (patient_id mod 10 < 7 → train); a patient never appears in both sets.
- **Models & measured results (synthetic, v1.0.0):**

| Model | Task | Result |
| --- | --- | --- |
| RandomForest (selected) | 3-class simulated risk | accuracy 0.989, macro F1 0.970, ROC-AUC (OvR) 0.9998 |
| LogisticRegression (baseline) | 3-class simulated risk | accuracy 0.858, macro F1 0.828, ROC-AUC 0.960 |
| IsolationForest | anomaly detection vs simulation-defined anomaly truth | precision 0.28, recall 1.00, FPR 0.025 |
| Trend analysis (slope + magnitude rules, 48 h) | gradual-deterioration windows | precision 0.80, recall 0.60, F1 0.69 |
| Missingness rules | injected gaps / delayed readings | precision 1.00 / 1.00, recall 1.00 / 1.00 |

Dataset: 4,811 feature windows from 45 patients (3,342 train / 1,469 test; 33 train / 12 test patients;
class balance normal 4,236 / review 539 / urgent 36). SHAP TreeExplainer provides top contributing
factors for each classification. See `documentation/ML_METHODOLOGY.md` and `models/metadata.json`
(including limitations).

**Safety:** outputs are decision-support signals, not diagnoses or predictions of certain
deterioration; thresholds are configurable and unvalidated; no clinical accuracy is claimed.

---

## 7. CareProof Standard (proposed v1.0)

Five pillars — Patient Safety (SAF), Equipment Reliability (EQP), Caregiver Competency (CRG), Clinical
Monitoring (MON), Patient Outcomes & Experience (OUT) — default 20 points each, 20 indicators.
For every indicator the engine computes **observed performance from database evidence** and applies:

- positive indicator: `score = min(observed / required, 1) × weight`
- negative indicator (adverse events, unplanned transfers): `score = max(0, 1 − observed / required) × weight`
- missing / unverified evidence: **0 points** (never full points)
- not-applicable indicator: excluded; pillar weight redistributed over applicable indicators
- pillar with no applicable indicators: excluded; total rescaled to 100
- **critical safety gate:** any critical indicator below 50 % of its weight → `gate_status = blocked`
  and the provisional band is suppressed regardless of the average ("a high average cannot conceal a
  serious safety failure")
- score bands are explicitly labelled *provisional — NOT a certification*.

Weights, required performance, critical flags and active state are editable by administrators
(CareProof Standard page → Save standard; stored in `careproof_pillars` / `careproof_indicators`).
The same engine powers the assessment detail page and the PDF/CSV report. Full text:
`documentation/SCORING_METHODOLOGY.md`.

---

## 8. Real-time architecture

```
Device / External API / Manual entry / Device simulator
   → validation (Pydantic / adapter validation)  → timestamp & patient mapping
   → vital_readings (source-labelled)             → early-warning rules + ML risk model
   → alerts (deduplicated)                        → WebSocket broadcast (/ws)
   → live dashboard (Patient Monitoring)          → persisted history
```

- **Device simulator** (`app/devices/simulator.py`): scenarios `normal | mixed | deterioration | outage`,
  configurable interval, inject events `abnormal | sudden_change | missing | delayed | disconnect | recovery`.
  Start/pause/resume/stop from the Patient Monitoring page. Every reading is `source=device_stream`,
  `is_simulated=true`; live alerts are titled `[SIMULATED LIVE]`.
- **External ingestion:** `POST /api/ingest/observations` with `X-Device-Key` (demo key shown to
  admin/doctor in Settings; override via settings row `device_ingest_key`) accepts `patient_code` +
  parameter values, stores `source=device_api`, validates ranges/timestamps and triggers analysis.
  **No credential was invented; nothing external is called by default.**
- **Adapters** (`app/devices/adapters.py`): `mock`, `webhook`, `rest_api` (performs a real HTTP check
  only when an endpoint is configured and "Test connection" is clicked), `mqtt` (reports
  `not_configured` — broker + optional dependency not present). Statuses are explicit.
- **Mode switching** is global (top bar). Static demo and live data never mix without labels; the
  dashboard and monitoring overview report their source list and `as_of` timestamp.
- **Freshness:** readings older than 90 min (configurable) are flagged stale and never presented as
  current; missing observations are detected against the care-plan cadence.

---

## 9. Project structure

```
careproof-ai/
├── backend/
│   ├── app/
│   │   ├── main.py            FastAPI app, rate limiting, WebSocket /ws, SPA hosting
│   │   ├── config.py database.py models.py schemas.py security.py deps.py audit.py serializers.py
│   │   ├── bootstrap.py       seed → train → baseline assessments
│   │   ├── seed.py            synthetic dataset generator (seed 42)
│   │   ├── routers/           auth, dashboard, patients, monitoring, risk, careproof, equipment,
│   │   │                      caregivers, incidents, outcomes, research, reports, devices, settings
│   │   ├── services/          careproof_engine.py, early_warning.py, competency.py, reporting.py
│   │   ├── ml/                features.py, train.py, predict.py
│   │   ├── devices/           adapters.py, simulator.py
│   │   └── realtime/          ws_manager.py
│   ├── tests/                 29 pytest tests (auth/RBAC, ML, CareProof, API, realtime)
│   ├── data/                  SQLite database + generated reports
│   └── requirements.txt
├── frontend/
│   ├── src/pages/             15 pages (Login, Overview, Patients, PatientDetail, Monitoring,
│   │                          RiskAnalysis, CareProof, CareProofAssessmentDetail, Equipment,
│   │                          Caregivers, Incidents, Outcomes, Research, Reports, Settings)
│   ├── src/components/        ui.tsx, Layout.tsx
│   ├── src/context/           AuthContext, ModeContext
│   └── dist/                  production build (served by FastAPI)
├── datasets/synthetic/        CSV snapshots of the synthetic dataset
├── datasets/processed/        ML feature frame CSV
├── models/                    risk_rf.joblib, risk_logreg.joblib, anomaly_if.joblib, metadata.json
├── research/                  evidence_library.json (22 verified sources), evidence_notes.md
├── documentation/             ARCHITECTURE, SCORING_METHODOLOGY, ML_METHODOLOGY, DEPLOYMENT, API
├── Dockerfile · docker-compose.yml · .env.example · README.md
```

---

## 10. Tests & verification performed

- `backend/tests` — **29 passed**: login/RBAC scoping (nurse/caregiver/researcher/admin), ML label rule
  & no-leakage check, patient-level split disjointness, trend/missingness behaviour, CareProof formula
  & gate & missing-evidence checks, config permissions, patient CRUD, manual vitals → early-warning
  alert → emergency instructions, alert workflow, external ingestion key validation, equipment
  lifecycle, caregiver assessment validation rules, incident workflow guards, PDF/CSV report
  generation (magic bytes + metadata), research workspace, settings/user management, WebSocket hello +
  live simulator updates + permissions.
- Browser journey (real Chrome via agent-browser): login as admin → Overview rendered with computed
  KPIs/charts → patient detail tabs → Live Monitoring Mode → Start simulator → WebSocket feed
  received simulated labelled readings → Stop → back to Static Demo Mode → all 12 sections rendered
  without error states.
- API smoke checks across every GET endpoint.

## 11. Known limitations (stated openly)

- All patient data, labels, alerts and outcomes are synthetic; ML metrics measure internal
  consistency on simulated labels and **do not** demonstrate clinical accuracy.
- The CareProof Standard (weights, required performance, critical thresholds) is a proposed framework;
  it needs qualified clinical review and independent validation.
- Early-warning thresholds are configurable operational values inspired by NEWS2 concepts — not NEWS2
  and not clinically validated.
- MQTT and a real REST device integration require credentials/hardware that do not exist here; their
  adapters are present and honestly report `not_configured`. The webhook ingestion path and simulator
  are fully functional.
- Preview links are time-limited (~24 h) and tied to the machine running the service.
- Text extraction from arbitrary uploaded PDFs was not part of this build (no document-upload module
  was requested in the module list); research evidence is curated, not parsed.

**CareProof AI — From Promise to Proof.**
