"""CareProof AI - FastAPI application entry point.

Serves the REST API under /api, WebSocket live updates at /ws, and (when a frontend build exists)
the React single-page application from frontend/dist.
"""
import asyncio, time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from .config import (ALLOWED_ORIGINS, RATE_LIMIT_GENERAL_PER_MIN, RATE_LIMIT_AUTH_PER_MIN, REPO_DIR,
                     DATASET_NOTICE, MODEL_VERSION, METHODOLOGY_VERSION)
from .security import decode_access_token
from .realtime.ws_manager import manager
from .devices.simulator import simulator

from .routers import (auth, dashboard, patients, monitoring, risk, careproof, equipment, caregivers,
                      incidents, outcomes, research, reports, devices, settings)

FRONTEND_DIST = REPO_DIR / "frontend" / "dist"
_hits = defaultdict(deque)


@asynccontextmanager
async def lifespan(app: FastAPI):
    manager.loop = asyncio.get_running_loop()
    try:
        from .bootstrap import bootstrap
        await asyncio.to_thread(bootstrap)
    except Exception as e:  # keep the API reachable so the error can be inspected
        print(f"[startup] bootstrap warning: {type(e).__name__}: {e}")
    yield


app = FastAPI(title="CareProof AI", version="1.0.0", lifespan=lifespan,
              description="Intelligent Hospital-Grade Home Healthcare Assessment, Prediction & Monitoring Platform. "
                          "Decision-support prototype - not a substitute for clinical judgement; not for clinical use.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS if ALLOWED_ORIGINS != ["*"] else ["*"],
    allow_credentials=False, allow_methods=["*"], allow_headers=["*"],
)


@app.middleware("http")
async def security_and_rate_limit(request, call_next):
    path = request.url.path
    if path.startswith("/api/"):
        ip = request.client.host if request.client else "unknown"
        bucket = "auth" if path in ("/api/auth/login", "/api/auth/change-password") else "general"
        limit = RATE_LIMIT_AUTH_PER_MIN if bucket == "auth" else RATE_LIMIT_GENERAL_PER_MIN
        now = time.time()
        dq = _hits[(ip, bucket)]
        while dq and dq[0] < now - 60:
            dq.popleft()
        if len(dq) >= limit:
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Please retry shortly."},
                                headers={"Retry-After": "30"})
        dq.append(now)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "CareProof AI", "version": "1.0.0", "model_version": MODEL_VERSION,
            "methodology_version": METHODOLOGY_VERSION, "notice": DATASET_NOTICE,
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


for r in (auth.router, dashboard.router, patients.router, monitoring.router, risk.router, careproof.router,
          equipment.router, caregivers.router, incidents.router, outcomes.router, research.router,
          reports.router, devices.router, settings.router):
    app.include_router(r)


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, token: str = Query(default="")):
    payload = decode_access_token(token)
    if not payload:
        await ws.close(code=1008)
        return
    await manager.connect(ws)
    try:
        await ws.send_json({"type": "hello", "data": {"simulator": simulator.snapshot(),
                                                      "notice": "Live channel connected. Simulated readings are labelled is_simulated=true."}})
        while True:
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception:
        manager.disconnect(ws)


class SPAStaticFiles(StaticFiles):
    """Serve the built SPA; unknown non-API paths fall back to index.html."""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except Exception:
            if path.startswith("api") or path.startswith("ws"):
                raise
            return await super().get_response("index.html", scope)


if FRONTEND_DIST.exists():
    app.mount("/", SPAStaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
else:
    @app.get("/")
    def root():
        return {"service": "CareProof AI API", "docs": "/docs", "health": "/api/health",
                "note": "Frontend build not found. Run `npm run build` in frontend/."}
