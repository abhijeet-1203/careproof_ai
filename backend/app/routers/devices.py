from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import DeviceConfig, VitalReading, User
from ..schemas import DeviceCreate, DeviceUpdate, SimulatorStart, SimulatorInject
from ..deps import get_current_user, require_roles
from ..security import utcnow
from ..audit import log_action
from ..devices.adapters import get_adapter
from ..devices.simulator import simulator
from ..realtime.ws_manager import manager

router = APIRouter(prefix="/api", tags=["devices"])


def dev_dict(d: DeviceConfig) -> dict:
    return {"id": d.id, "provider": d.provider, "name": d.name, "endpoint": d.endpoint, "auth_type": d.auth_type,
            "auth_secret_masked": d.auth_secret_masked, "device_identifier": d.device_identifier,
            "patient_mapping": d.patient_mapping or {}, "refresh_interval_s": d.refresh_interval_s,
            "supported_params": d.supported_params or [], "status": d.status, "status_note": d.status_note,
            "last_connected_at": d.last_connected_at.isoformat() + "Z" if d.last_connected_at else None,
            "created_at": d.created_at.isoformat() + "Z" if d.created_at else None}


@router.get("/devices")
def list_devices(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [dev_dict(d) for d in db.query(DeviceConfig).order_by(DeviceConfig.id).all()]


@router.post("/devices", status_code=201)
def create_device(body: DeviceCreate, request: Request, user: User = Depends(require_roles("admin", "doctor")),
                  db: Session = Depends(get_db)):
    if body.provider not in ("mock", "webhook", "rest_api", "mqtt"):
        raise HTTPException(status_code=400, detail="provider must be mock, webhook, rest_api or mqtt")
    masked = None
    if body.auth_secret:
        masked = "••••" + body.auth_secret[-4:] if len(body.auth_secret) > 4 else "••••"
    status = "mock_ready" if body.provider == "mock" else ("configured" if body.provider == "webhook" else "not_configured")
    d = DeviceConfig(provider=body.provider, name=body.name, endpoint=body.endpoint, auth_type=body.auth_type,
                     auth_secret_masked=masked, device_identifier=body.device_identifier,
                     patient_mapping=body.patient_mapping, refresh_interval_s=body.refresh_interval_s,
                     supported_params=body.supported_params, status=status,
                     status_note="Adapter registered. Use Test connection to verify." if body.provider != "mock"
                     else "Test stream adapter ready.")
    db.add(d); db.flush()
    log_action(db, user, "device_adapter_registered", "device_config", d.id, f"{d.provider}:{d.name}",
               request.client.host if request.client else None, commit=False)
    db.commit(); db.refresh(d)
    return dev_dict(d)


@router.patch("/devices/{device_id}")
def update_device(device_id: int, body: DeviceUpdate, request: Request, user: User = Depends(require_roles("admin", "doctor")),
                  db: Session = Depends(get_db)):
    d = db.query(DeviceConfig).filter(DeviceConfig.id == device_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Device adapter not found")
    data = body.model_dump(exclude_unset=True)
    secret = data.pop("auth_secret", None)
    if secret:
        d.auth_secret_masked = "••••" + secret[-4:] if len(secret) > 4 else "••••"
    for k, v in data.items():
        setattr(d, k, v)
    if d.provider == "rest_api":
        d.status = "not_configured" if not d.endpoint else "configured"
    log_action(db, user, "device_adapter_updated", "device_config", d.id, d.name,
               request.client.host if request.client else None, commit=False)
    db.commit()
    return dev_dict(d)


@router.post("/devices/{device_id}/test")
def test_device(device_id: int, request: Request, user: User = Depends(require_roles("admin", "doctor")),
                db: Session = Depends(get_db)):
    d = db.query(DeviceConfig).filter(DeviceConfig.id == device_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Device adapter not found")
    adapter = get_adapter(d.provider)
    res = adapter.test_connection({"endpoint": d.endpoint, "auth_type": d.auth_type}, None)
    d.status = res["status"]
    d.status_note = res["message"]
    d.last_connected_at = utcnow() if res["ok"] else d.last_connected_at
    log_action(db, user, "device_connection_tested", "device_config", d.id, f"{d.provider}: {res['status']}",
               request.client.host if request.client else None, commit=False)
    db.commit()
    return {"ok": res["ok"], "status": d.status, "message": res["message"], "checked_at": utcnow().isoformat() + "Z"}


@router.delete("/devices/{device_id}")
def delete_device(device_id: int, request: Request, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    d = db.query(DeviceConfig).filter(DeviceConfig.id == device_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Device adapter not found")
    if d.provider == "mock" or d.provider == "webhook":
        raise HTTPException(status_code=400, detail="Built-in adapters cannot be removed")
    db.delete(d); db.commit()
    log_action(db, user, "device_adapter_removed", "device_config", device_id, d.name,
               request.client.host if request.client else None)
    return {"ok": True}


# ---------------- simulator + realtime ----------------
@router.get("/devices/simulator")
def simulator_state(user: User = Depends(get_current_user)):
    return simulator.snapshot()


@router.post("/devices/simulator/start")
async def simulator_start(body: SimulatorStart, request: Request, user: User = Depends(require_roles("admin", "doctor")),
                          db: Session = Depends(get_db)):
    if body.scenario not in ("normal", "mixed", "deterioration", "outage"):
        raise HTTPException(status_code=400, detail="scenario must be normal, mixed, deterioration or outage")
    snap = await simulator.start(body.patient_ids, body.scenario, body.interval_s)
    log_action(db, user, "live_session_started", "live_session", None, f"scenario={body.scenario} interval={body.interval_s}",
               request.client.host if request.client else None)
    return snap


@router.post("/devices/simulator/pause")
async def simulator_pause(user: User = Depends(require_roles("admin", "doctor"))):
    return await simulator.pause()


@router.post("/devices/simulator/resume")
async def simulator_resume(user: User = Depends(require_roles("admin", "doctor"))):
    return await simulator.resume()


@router.post("/devices/simulator/stop")
async def simulator_stop(request: Request, user: User = Depends(require_roles("admin", "doctor")), db: Session = Depends(get_db)):
    snap = await simulator.stop()
    log_action(db, user, "live_session_stopped", "live_session", None, "",
               request.client.host if request.client else None)
    return snap


@router.post("/devices/simulator/inject")
async def simulator_inject(body: SimulatorInject, user: User = Depends(require_roles("admin", "doctor"))):
    try:
        return simulator.inject(body.patient_id, body.event)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/realtime/status")
def realtime_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"ws_clients": manager.count, "simulator": simulator.snapshot(),
            "live_readings": db.query(VitalReading).filter(VitalReading.source == "device_stream").count(),
            "manual_readings": db.query(VitalReading).filter(VitalReading.source == "manual").count(),
            "device_api_readings": db.query(VitalReading).filter(VitalReading.source == "device_api").count()}
