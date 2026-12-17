# Deployment guide

## Local (development)
```bash
cd backend && pip install -r requirements.txt && python -m app.bootstrap
uvicorn app.main:app --reload --port 8000
cd ../frontend && pnpm install && pnpm dev    # http://localhost:5173
```

## Single-port production build (what the live demo uses)
```bash
cd frontend && pnpm install && pnpm build     # -> frontend/dist
cd ../backend && python -m app.bootstrap && uvicorn app.main:app --host 0.0.0.0 --port 8000
```
FastAPI mounts `frontend/dist` at `/` with an SPA fallback; API stays on `/api/*`, WebSocket on `/ws`.

## Docker
```bash
docker compose up --build -d          # http://localhost:8000
```
`Dockerfile` installs `backend/requirements.txt` (FastAPI, uvicorn, SQLAlchemy, scikit-learn, pandas,
numpy, joblib, shap, reportlab, httpx, websockets, pytest) and copies backend + built frontend +
research + models + datasets. On first start the lifespan runs `bootstrap()` if the DB is empty.

## PostgreSQL (production)
Set `CAREPROOF_DB_URL=postgresql+psycopg://user:pass@host:5432/careproof` (add `psycopg[binary]` to
requirements). SQLAlchemy models and JSON columns are portable; `func.date()` grouping in dashboard
queries should be reviewed for the PostgreSQL dialect (use `date_trunc`) before production use —
SQLite is the default and tested configuration.

## Production hardening checklist
- Set a long random `CAREPROOF_JWT_SECRET`; rotate demo passwords.
- Terminate TLS at a reverse proxy; restrict `CAREPROOF_CORS_ORIGINS`.
- Replace the in-process rate limiter with a gateway/Redis limiter when running multiple workers.
- Use a real device ingest key per gateway (settings row `device_ingest_key` is a demo key).
- Run behind a single worker when using the in-process WebSocket manager (or add a Redis pub/sub broker).
- Schedule backups of `backend/data/careproof.db` and `backend/data/reports/`.

## Operational notes
- `POST /api/admin/reset-data` (admin) regenerates the synthetic dataset, retrains models and recomputes
  baseline assessments (~40–60 s, blocking); the device simulator is stopped first.
- Models: `python -m app.ml.train` rewrites `models/*.joblib` and `models/metadata.json`.
- Reports are written to `backend/data/reports/` and listed in the `reports` table.
- Health check: `GET /api/health`; OpenAPI docs: `/docs`.
- Preview/exposed ports expire (≈24 h); re-expose the service port when needed.

## Tests
```bash
cd backend && python -m pytest tests -q      # 29 passed on the seeded synthetic database
```
The suite copies `data/careproof.db` to a temp file, relaxes rate limits and exercises auth/RBAC, ML,
CareProof engine, API workflows, reports and WebSocket/simulator behaviour.
