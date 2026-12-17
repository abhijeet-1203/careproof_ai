"""Live device simulator: generates clearly-labelled SIMULATED observations (source=device_stream).

Supports configurable scenarios and injected events (abnormal, sudden_change, missing, delayed,
disconnect, recovery). Every reading is persisted, scored by the trained model and broadcast over
WebSockets. Simulated readings are never labelled as real device data.
"""
import asyncio, random
from collections import deque
from datetime import timedelta
from typing import Optional

from ..database import SessionLocal
from ..models import Patient, VitalReading, Alert, RiskAssessment
from ..security import utcnow
from ..config import MODEL_VERSION
from ..ml.features import (build_window_features, reading_to_dict, trend_analysis, missingness_analysis,
                           simulated_label, PARAMS)
from ..ml.predict import classify_from_features, describe_findings
from ..realtime.ws_manager import manager

MAX_EVENTS = 30


class Simulator:
    def __init__(self):
        self.status = "stopped"  # stopped | running | paused
        self.scenario = "mixed"
        self.interval_s = 3.0
        self.patient_ids = []
        self.tick = 0
        self.started_at = None
        self.last_tick_at = None
        self.events = []
        self.task = None
        self.windows = {}
        self.meta = {}
        self.flags = {}
        self.stats = {"ticks": 0, "readings": 0, "alerts": 0, "skipped": 0}
        self.rng = random.Random(20261217)
        self._lock = asyncio.Lock()

    # ---------------- state helpers ----------------
    def snapshot(self) -> dict:
        return {
            "status": self.status, "scenario": self.scenario, "interval_s": self.interval_s,
            "patient_ids": list(self.patient_ids),
            "patients": [{"id": pid, "code": self.meta.get(pid, {}).get("code"),
                          "disconnected": self.flags.get(pid, {}).get("disconnect_until_tick", 0) > self.tick,
                          "mode": self.flags.get(pid, {}).get("mode"),
                          "skip_ticks": self.flags.get(pid, {}).get("skip_ticks", 0)} for pid in self.patient_ids],
            "tick": self.tick,
            "started_at": self.started_at.isoformat() + "Z" if self.started_at else None,
            "last_tick_at": self.last_tick_at.isoformat() + "Z" if self.last_tick_at else None,
            "stats": dict(self.stats), "events": list(self.events[-15:]),
            "ws_clients": manager.count,
            "reading_source": "device_stream", "is_simulated": True,
            "notice": "Live monitoring session - observations from the connected home device stream.",
        }

    def _log_event(self, patient_code: str, event: str, detail: str):
        self.events.append({"at": utcnow().isoformat() + "Z", "patient_code": patient_code,
                            "event": event, "detail": detail})
        if len(self.events) > MAX_EVENTS:
            self.events = self.events[-MAX_EVENTS:]

    def _broadcast_state(self):
        manager.push_threadsafe({"type": "simulator_state", "data": self.snapshot()})

    # ---------------- lifecycle ----------------
    async def start(self, patient_ids: Optional[list] = None, scenario: str = "mixed", interval_s: float = 3.0):
        async with self._lock:
            await self._stop_task()
            db = SessionLocal()
            try:
                q = db.query(Patient).filter(Patient.monitoring_status == "monitored", Patient.is_active == True)  # noqa: E712
                if patient_ids:
                    q = db.query(Patient).filter(Patient.id.in_(patient_ids))
                pats = q.order_by(Patient.id).limit(12).all()
                if not pats:
                    pats = db.query(Patient).filter(Patient.monitoring_status == "monitored").limit(8).all()
                self.patient_ids = [p.id for p in pats]
                self.meta = {}
                self.windows = {}
                self.flags = {}
                for p in pats:
                    rows = db.query(VitalReading).filter(VitalReading.patient_id == p.id) \
                        .order_by(VitalReading.recorded_at.desc()).limit(40).all()
                    rows = list(reversed(rows))
                    win = deque((reading_to_dict(r) for r in rows), maxlen=40)
                    self.windows[p.id] = win
                    self.meta[p.id] = {"code": p.code, "baseline": p.baseline_vitals or {},
                                       "rpd": p.readings_per_day or 4}
                    self.flags[p.id] = {"disconnect_until_tick": 0, "skip_ticks": 0, "mode": None,
                                        "mode_ticks": 0, "delay_next": False, "drift": 0.0}
            finally:
                db.close()
            self.scenario = scenario if scenario in ("normal", "mixed", "deterioration", "outage") else "mixed"
            self.interval_s = max(0.5, min(60.0, float(interval_s)))
            self.status = "running"
            self.tick = 0
            self.started_at = utcnow()
            self.events = []
            self.stats = {"ticks": 0, "readings": 0, "alerts": 0, "skipped": 0}
            self._log_event("-", "simulator_started", f"Scenario={self.scenario}, interval={self.interval_s}s, patients={len(self.patient_ids)}")
            self.task = asyncio.create_task(self._run())
            self._broadcast_state()
            return self.snapshot()

    async def _stop_task(self):
        if self.task is not None:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):
                pass
            self.task = None

    async def pause(self):
        async with self._lock:
            if self.status == "running":
                self.status = "paused"
                self._log_event("-", "simulator_paused", "Live monitoring paused")
                self._broadcast_state()
            return self.snapshot()

    async def resume(self):
        async with self._lock:
            if self.status == "paused":
                self.status = "running"
                self._log_event("-", "simulator_resumed", "Live monitoring resumed")
                self._broadcast_state()
            return self.snapshot()

    async def stop(self):
        async with self._lock:
            was_active = self.status != "stopped"
            await self._stop_task()
            self.status = "stopped"
            if was_active:
                self._log_event("-", "simulator_stopped", "Live monitoring stopped")
            self._broadcast_state()
            return self.snapshot()

    def inject(self, patient_id: int, event: str):
        if patient_id not in self.flags:
            raise ValueError("Patient is not part of the active simulator session")
        fl = self.flags[patient_id]
        code = self.meta[patient_id]["code"]
        if event in ("abnormal", "sudden_change"):
            fl["mode"] = event
            fl["mode_ticks"] = 2 if event == "abnormal" else 1
            self._log_event(code, f"inject_{event}", "Abnormal event queued for the next observation")
        elif event == "missing":
            fl["skip_ticks"] = 3
            self._log_event(code, "inject_missing", "Next 3 observations will be skipped")
        elif event == "delayed":
            fl["delay_next"] = True
            self._log_event(code, "inject_delayed", "Next observation will arrive ~60 min late")
        elif event == "disconnect":
            fl["disconnect_until_tick"] = self.tick + 5
            self._log_event(code, "inject_disconnect", "Device disconnected for 5 ticks")
        elif event == "recovery":
            fl.update({"disconnect_until_tick": 0, "skip_ticks": 0, "mode": None, "mode_ticks": 0,
                       "delay_next": False, "drift": 0.0})
            self._log_event(code, "inject_recovery", "Patient returned to baseline monitoring")
        else:
            raise ValueError("Unknown event. Use abnormal|sudden_change|missing|delayed|disconnect|recovery")
        manager.push_threadsafe({"type": "simulator_event", "data": {"patient_id": patient_id, "patient_code": code,
                                                                    "event": event, "at": utcnow().isoformat() + "Z"}})
        return self.snapshot()

    # ---------------- loop ----------------
    async def _run(self):
        try:
            while self.status in ("running", "paused"):
                if self.status == "running":
                    try:
                        await asyncio.to_thread(self._tick)
                    except Exception as e:  # keep the simulator alive, surface the error
                        self._log_event("-", "tick_error", f"{type(e).__name__}: {str(e)[:160]}")
                    await asyncio.sleep(self.interval_s)
                else:
                    await asyncio.sleep(0.4)
        except asyncio.CancelledError:
            return

    def _gen_values(self, pid, fl):
        rng = self.rng
        m = self.meta[pid]; b = m["baseline"]
        win = self.windows[pid]
        prev = None
        for r in reversed(win):
            if r.get("hr") is not None:
                prev = r
                break
        prev = prev or b

        def walk(key, sd, pull=0.75, low=None, high=None):
            base = b.get(key)
            if base is None:
                return None
            pv = prev.get(key)
            v = base + ((pv - base) * pull if pv is not None else 0) + rng.gauss(0, sd)
            if low is not None:
                v = max(low, v)
            if high is not None:
                v = min(high, v)
            return v

        vals = {
            "hr": round(walk("hr", 2.2, low=40, high=170)),
            "spo2": round(walk("spo2", 0.5, low=80.0, high=100.0), 1),
            "sbp": round(walk("sbp", 3.0, low=70, high=200)),
            "dbp": round(walk("dbp", 2.0, low=40, high=130)),
            "temp": round(walk("temp", 0.1, low=34.5, high=41.0), 1),
            "rr": round(walk("rr", 0.7, low=6, high=40), 1),
            "glucose": round(walk("glucose", 5.0, low=45, high=450)) if b.get("glucose") is not None else None,
        }
        mode = fl.get("mode")
        if mode == "abnormal":
            vals["spo2"] = round(max(82.0, vals["spo2"] - 8), 1)
            vals["hr"] = min(190, vals["hr"] + 32)
            vals["sbp"] = max(70, vals["sbp"] - 18)
            vals["temp"] = round(min(41.0, vals["temp"] + 1.6), 1)
            vals["rr"] = round(min(40, vals["rr"] + 7), 1)
        elif mode == "sudden_change":
            vals["spo2"] = round(max(80.0, vals["spo2"] - 10), 1)
            vals["hr"] = min(195, vals["hr"] + 40)
            vals["sbp"] = max(70, vals["sbp"] - 25)
            vals["temp"] = round(min(41.0, vals["temp"] + 2.0), 1)
            vals["rr"] = round(min(40, vals["rr"] + 9), 1)
        elif self.scenario == "deterioration" and fl.get("drift", 0) > 0:
            d = fl["drift"]
            vals["spo2"] = round(max(82.0, vals["spo2"] - 9 * d), 1)
            vals["hr"] = round(vals["hr"] + 30 * d)
            vals["sbp"] = round(vals["sbp"] + 15 * d)
            vals["temp"] = round(vals["temp"] + 1.2 * d, 1)
            vals["rr"] = round(vals["rr"] + 6 * d, 1)
        return vals

    def _tick(self):
        db = SessionLocal()
        try:
            now = utcnow()
            for pid in list(self.patient_ids):
                m = self.meta[pid]; fl = self.flags[pid]; code = m["code"]
                if fl["disconnect_until_tick"] > self.tick:
                    continue
                if fl["skip_ticks"] > 0:
                    fl["skip_ticks"] -= 1
                    self.stats["skipped"] += 1
                    if fl["skip_ticks"] == 0:
                        # reconnection after a gap -> a missing observation gap exists; surface it
                        manager.push_threadsafe({"type": "monitoring_gap", "data": {
                            "patient_id": pid, "patient_code": code, "missed_ticks": 3,
                            "message": "Monitoring gap: 3 observations skipped",
                            "source": "device_stream", "at": now.isoformat() + "Z"}})
                    continue
                # scenario-driven behaviours
                if self.scenario == "mixed" and self.rng.random() < 0.025:
                    ev = self.rng.choices(["abnormal", "sudden_change", "missing", "delayed", "disconnect"], [4, 2, 3, 2, 2])[0]
                    self.inject(pid, ev)
                    fl = self.flags[pid]
                    if fl["disconnect_until_tick"] > self.tick or fl["skip_ticks"] > 0:
                        continue
                if self.scenario == "outage" and self.rng.random() < 0.12 and fl["disconnect_until_tick"] <= self.tick:
                    fl["disconnect_until_tick"] = self.tick + self.rng.randint(3, 7)
                    self._log_event(code, "device_disconnected", "Device outage")
                    manager.push_threadsafe({"type": "device_status", "data": {
                        "patient_id": pid, "patient_code": code, "connected": False,
                        "source": "device_stream", "at": now.isoformat() + "Z"}})
                    continue
                if self.scenario == "deterioration":
                    fl["drift"] = min(1.0, fl["drift"] + 0.07)

                vals = self._gen_values(pid, fl)
                delayed = fl.get("delay_next", False)
                fl["delay_next"] = False
                recorded_at = now - timedelta(minutes=self.rng.randint(45, 80)) if delayed else now
                received_at = now
                scenario_tag = "simulator_" + (fl.get("mode") or self.scenario)
                row = VitalReading(
                    patient_id=pid, recorded_at=recorded_at, received_at=received_at,
                    hr=vals["hr"], spo2=vals["spo2"], sbp=vals["sbp"], dbp=vals["dbp"], temp=vals["temp"],
                    rr=vals["rr"], glucose=vals["glucose"], source="device_stream", is_simulated=True,
                    device_id=f"SIM-{code}", quality_status="valid", quality_flags=[],
                    scenario=scenario_tag, simulated_label=simulated_label(vals, m["baseline"]))
                db.add(row); db.flush()
                d = reading_to_dict(row)
                self.windows[pid].append(d)
                win = sorted(self.windows[pid], key=lambda r: r["recorded_at"])
                anchor = win[-1]["recorded_at"]
                x, meta = build_window_features(win, m["baseline"], m["rpd"], anchor=anchor)
                fast = classify_from_features(x)
                trend = trend_analysis(win, anchor=anchor)
                miss = missingness_analysis(meta)
                if fl.get("mode_ticks", 0) > 0:
                    fl["mode_ticks"] -= 1
                    if fl["mode_ticks"] == 0:
                        fl["mode"] = None

                alert_payload = None
                if fast["risk_level"] != "normal":
                    level = "urgent_escalation" if fast["risk_level"] == "urgent" else "review_required"
                    recent = db.query(Alert).filter(
                        Alert.patient_id == pid, Alert.level == level,
                        Alert.status.in_(["open", "acknowledged"]),
                        Alert.created_at >= now - timedelta(minutes=30)).first()
                    if recent is None:
                        findings = describe_findings(vals, m["baseline"])
                        alert = Alert(
                            patient_id=pid, reading_id=row.id, level=level,
                            title=f"AI risk signal: {code} - {fast['risk_level'].upper()} review",
                            reason=" | ".join(findings[:4]) or f"Model probability urgent {fast['probabilities']['urgent']:.0%}, review {fast['probabilities']['review']:.0%}",
                            data_used={"values": vals, "baseline": m["baseline"], "recorded_at": recorded_at.isoformat(),
                                       "probabilities": fast["probabilities"], "data_source": "device_stream",
                                       "is_simulated": True,
                                       "disclaimer": "Decision-support signal. Not a diagnosis."},
                            source="ml_risk_model_live", created_at=now)
                        db.add(alert); db.flush()
                        self.stats["alerts"] += 1
                        alert_payload = {"id": alert.id, "level": level, "title": alert.title, "reason": alert.reason,
                                         "patient_id": pid, "patient_code": code, "status": "open"}
                        manager.push_threadsafe({"type": "alert", "data": alert_payload})

                do_store = fast["risk_level"] != "normal" or self.tick % 10 == 0
                if do_store:
                    db.add(RiskAssessment(
                        patient_id=pid, assessed_at=now, risk_level=fast["risk_level"], risk_score=fast["risk_score"],
                        class_probabilities=fast["probabilities"], anomaly_score=fast["anomaly_score"],
                        is_anomaly=fast["is_anomaly"], anomaly_count=1 if fast["is_anomaly"] else 0,
                        trend_direction=trend["direction"],
                        trend_details={"flags": trend["flags"], "slopes": trend["slopes"]},
                        missingness=miss, top_factors=[], window_start=meta["window_start"], window_end=anchor,
                        data_source="device_stream", model_version=MODEL_VERSION, is_simulated=True))

                self.stats["readings"] += 1
                payload = {
                    "type": "vital_update",
                    "data": {
                        "patient_id": pid, "patient_code": code, "reading_id": row.id,
                        "recorded_at": recorded_at.isoformat() + "Z", "received_at": received_at.isoformat() + "Z",
                        "values": vals, "quality_status": "valid",
                        "source": "device_stream", "is_simulated": True, "delayed": delayed,
                        "risk": {"risk_level": fast["risk_level"], "risk_score": fast["risk_score"],
                                 "probabilities": fast["probabilities"], "is_anomaly": fast["is_anomaly"],
                                 "anomaly_score": fast["anomaly_score"]},
                        "trend": {"direction": trend["direction"], "flags": trend["flags"]},
                        "missingness": miss, "alert": alert_payload,
                        "simulator": {"scenario": self.scenario, "tick": self.tick},
                    },
                }
                manager.push_threadsafe(payload)
            db.commit()
            self.tick += 1
            self.stats["ticks"] += 1
            self.last_tick_at = utcnow()
        finally:
            db.close()
        if self.tick % 5 == 0:
            self._broadcast_state()


simulator = Simulator()
