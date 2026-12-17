# API overview (base `/api`, JWT bearer unless noted)

Interactive docs: `/docs`. All list endpoints respect role scoping (nurse/caregiver = assigned
patients; researcher = de-identified names). Errors use `{"detail": ...}` with 400/401/403/404/409/422/429.

## Auth & users
- `POST /auth/login` `{email,password}` → `{token, user{id,email,name,role,capabilities}}`
- `GET /auth/me`, `POST /auth/logout`, `POST /auth/change-password` `{current_password,new_password}`
- `GET/POST /users`, `PATCH /users/{id}` (admin)
- `GET /audit-logs?limit=` (admin)

## Dashboard
- `GET /dashboard/summary?days=7|30|90&mode=demo|live` — KPIs, outcomes, risk & score distributions,
  equipment status, caregiver overview, vital trends, alert series, recent alerts/incidents, mode info
- `GET /dashboard/notifications`

## Patients
- `GET /patients?search=&monitoring_status=` · `POST /patients` · `GET /patients/{id}` ·
  `PATCH /patients/{id}` · `DELETE /patients/{id}` (admin, soft delete)
- `GET /patients/{id}/vitals?days=&mode=all|demo|live` · `POST /patients/{id}/vitals` (manual
  observation → early-warning evaluation → ML analysis → alert)
- `GET|POST /patients/{id}/care-records` · `GET /patients/{id}/risk` · `GET /patients/{id}/incidents`
  · `GET /patients/{id}/assessment` · `GET /patients/{id}/caregivers` · `GET /patients/{id}/equipment`
  · `GET /patients/{id}/outcomes` · `GET /patients/{id}/alerts`

## Monitoring, alerts, ingestion
- `GET /monitoring/overview?mode=demo|live` · `GET /monitoring/quality?mode=`
- `GET /alerts?status=&level=&patient_id=&limit=` · `POST /alerts/{id}/acknowledge` ·
  `POST /alerts/{id}/resolve` `{note}`
- `POST /ingest/observations` (header `X-Device-Key`; body `{patient_code|patient_id, hr, spo2, sbp,
  dbp, temp, rr, glucose, recorded_at?, device_id?}`) → `source=device_api`

## AI risk
- `GET /risk/models` (metadata, metrics, limitations) · `GET /risk/summary` ·
  `GET /risk/assessments?patient_id=` · `GET /risk/patient/{id}` ·
  `POST /risk/analyze/{patient_id}` · `POST /risk/analyze-all`

## CareProof Standard
- `GET /careproof/config` · `PUT /careproof/config` (admin: pillar weights; indicator weight,
  required_performance, critical, active)
- `POST /careproof/assess/{patient_id}` · `POST /careproof/assess-all`
- `GET /careproof/assessments?patient_id=&limit=` · `GET /careproof/assessments/{id}` · `GET /careproof/summary`

## Equipment, caregivers, incidents, outcomes
- `GET /equipment?status=&category=&search=` · `GET /equipment/summary` · `POST /equipment` ·
  `GET /equipment/{id}` (with service history) · `PATCH /equipment/{id}` · `DELETE /equipment/{id}` (retire) ·
  `POST /equipment/{id}/service` `{service_type, outcome, notes, performed_by}`
- `GET /caregivers` · `GET /caregivers/summary` · `POST /caregivers` · `GET /caregivers/{id}` ·
  `PATCH /caregivers/{id}` · `POST /caregivers/{id}/assessments` · `GET /caregivers/{id}/report`
- `GET /incidents?status=&category=&severity=&patient_id=&search=` · `GET /incidents/analytics` ·
  `POST /incidents` · `GET /incidents/{id}` · `PATCH /incidents/{id}` (workflow; closing requires
  resolution + root_cause + preventive_action)
- `GET /outcomes/summary` · `GET /outcomes/compare?dimension=quality_level|caregiver|equipment_category|patient`
  · `GET /outcomes/records` · `POST /outcomes`

## Research, reports, devices, settings
- `GET/POST /research/evidence`, `PATCH /research/evidence/{id}` · `GET/PUT /research/protocol` ·
  `GET /research/pilot-analysis`
- `GET /reports/types` · `POST /reports/generate` `{report_type, format: pdf|csv, patient_id?, params}` ·
  `GET /reports` · `GET /reports/{id}/download`
- `GET/POST /devices` · `PATCH/DELETE /devices/{id}` · `POST /devices/{id}/test`
- `GET /devices/simulator` · `POST /devices/simulator/start|pause|resume|stop|inject`
- `GET /realtime/status`
- `GET/PUT /settings` · `POST /admin/reset-data` (admin)

## WebSocket `/ws?token=<JWT>`
Server → client frames: `hello {simulator}`, `vital_update {patient_id, patient_code, values, source,
is_simulated, risk{...}, trend, missingness, alert?, early_warning?}`, `alert`, `alert_update`,
`simulator_state`, `simulator_event`, `monitoring_gap`, `device_status`, `pong`.
Client → server: `ping`.

## Report types
`patient_monitoring`, `patient_risk_history`, `careproof_assessment`, `equipment_safety`,
`caregiver_competency`, `incident_investigation`, `monthly_quality`, `research_pilot_analysis`.
