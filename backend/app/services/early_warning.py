"""Home-adapted clinical early-warning support.

Three configurable operational levels: informational, review_required, urgent_escalation.
Inspired by the NEWS2 concept of aggregating routine observations, but NOT NEWS2 and NOT a
clinically validated score. Thresholds live in system_settings['early_warning'] and can be
changed by an administrator after qualified clinical review.

Irregular home data: every evaluation carries the observation timestamp, freshness and
missingness; an old reading is never presented as a current reading.
"""
from datetime import timedelta
from typing import Dict, Any, Optional

DEFAULT_EARLY_WARNING = {
    "note": ("Home-adapted operational escalation levels. Conceptually informed by the NEWS2 idea of "
             "aggregating routine observations; this is NOT NEWS2 and NOT clinically validated. "
             "Thresholds are configurable and must be reviewed by qualified clinicians."),
    "freshness_minutes": 90,
    "missing_observation_multiplier": 1.5,
    "thresholds": {
        "spo2": {"urgent_below": 90, "review_below": 94, "urgent_drop": 6, "review_drop": 3},
        "hr": {"urgent_low": 45, "urgent_high": 130, "review_low": 55, "review_high": 110, "review_delta_high": 20},
        "sbp": {"urgent_low": 85, "urgent_high": 180, "review_low": 100, "review_high": 150, "review_drop": 25},
        "dbp": {"urgent_high": 120, "review_high": 95},
        "temp": {"urgent_low": 35.0, "urgent_high": 39.5, "review_low": 36.0, "review_high": 38.0, "review_delta_high": 1.2},
        "rr": {"urgent_low": 8, "urgent_high": 30, "review_low": 10, "review_high": 22, "review_delta_high": 5},
        "glucose": {"urgent_low": 54, "urgent_high": 400, "review_low": 70, "review_high": 250},
    },
}

LEVEL_LABELS = {
    "informational": "Informational",
    "review_required": "Review required",
    "urgent_escalation": "Urgent clinical escalation",
}

EMERGENCY_INSTRUCTIONS = [
    "If the patient is currently unwell or this reading is current and urgent: contact the treating clinical team immediately.",
    "If there is a life-threatening emergency, call emergency services (India: 112 / 108 ambulance) now.",
    "Do not delay escalation to wait for another reading. This system does not diagnose, prescribe or replace a clinician.",
]


def get_config(db) -> dict:
    from ..models import SystemSetting
    row = db.query(SystemSetting).filter(SystemSetting.key == "early_warning").first()
    if row and isinstance(row.value, dict):
        cfg = {**DEFAULT_EARLY_WARNING, **row.value}
        cfg["thresholds"] = {**DEFAULT_EARLY_WARNING["thresholds"], **(row.value.get("thresholds") or {})}
        return cfg
    return DEFAULT_EARLY_WARNING


def evaluate_reading(reading: dict, baseline: dict, config: Optional[dict] = None,
                     freshness_minutes: Optional[float] = None) -> Dict[str, Any]:
    """Rule-based operational early-warning evaluation of one observation."""
    cfg = config or DEFAULT_EARLY_WARNING
    th = cfg["thresholds"]
    baseline = baseline or {}
    urgent, review = [], []

    def add(bucket, msg):
        bucket.append(msg)

    v = reading or {}
    spo2 = v.get("spo2")
    if spo2 is not None:
        t = th["spo2"]
        if spo2 < t["urgent_below"]:
            add(urgent, f"SpO2 {spo2:g}% is below {t['urgent_below']}%")
        elif spo2 < t["review_below"]:
            add(review, f"SpO2 {spo2:g}% is below {t['review_below']}%")
        b = baseline.get("spo2")
        if b is not None and b - spo2 >= t.get("urgent_drop", 99):
            add(urgent, f"SpO2 is {b - spo2:g} points below baseline")
        elif b is not None and b - spo2 >= t.get("review_drop", 99):
            add(review, f"SpO2 is {b - spo2:g} points below baseline")

    def band(param, value, label, unit="", delta_key=None):
        if value is None:
            return
        t = th.get(param) or {}
        u_low, u_high = t.get("urgent_low"), t.get("urgent_high")
        r_low, r_high = t.get("review_low"), t.get("review_high")
        if (u_low is not None and value < u_low) or (u_high is not None and value > u_high):
            add(urgent, f"{label} {value:g}{unit} outside urgent range ({u_low}-{u_high}{unit})")
        elif (r_low is not None and value < r_low) or (r_high is not None and value > r_high):
            add(review, f"{label} {value:g}{unit} outside review range ({r_low}-{r_high}{unit})")
        b = baseline.get(param)
        if delta_key and b is not None:
            lim = t.get(delta_key)
            if param == "spo2":
                pass
            elif param == "sbp":
                if lim is not None and b - value >= lim:
                    add(review, f"{label} is {b - value:g}{unit} below baseline")
            elif lim is not None and value - b >= lim:
                add(review, f"{label} is {value - b:g}{unit} above baseline")

    band("hr", v.get("hr"), "Heart rate", " bpm", "review_delta_high")
    band("sbp", v.get("sbp"), "Systolic BP", " mmHg", "review_drop")
    band("temp", v.get("temp"), "Temperature", " C", "review_delta_high")
    band("rr", v.get("rr"), "Respiratory rate", "/min", "review_delta_high")
    band("glucose", v.get("glucose"), "Blood glucose", " mg/dL")
    if v.get("dbp") is not None:
        if v["dbp"] > th["dbp"]["urgent_high"]:
            add(urgent, f"Diastolic BP {v['dbp']:g} mmHg is above {th['dbp']['urgent_high']}")
        elif v["dbp"] > th["dbp"]["review_high"]:
            add(review, f"Diastolic BP {v['dbp']:g} mmHg is above {th['dbp']['review_high']}")

    stale_limit = cfg.get("freshness_minutes", 90)
    is_fresh = True if freshness_minutes is None else freshness_minutes <= stale_limit
    if urgent:
        level, reasons = "urgent_escalation", urgent + review
    elif review:
        level, reasons = "review_required", review
    elif not is_fresh:
        level, reasons = "informational", [f"Latest observation is {freshness_minutes:.0f} min old (freshness limit {stale_limit} min); a current observation is required"]
    else:
        level, reasons = "informational", ["All evaluated parameters are within the configured review ranges"]

    return {
        "level": level, "reasons": reasons, "is_fresh": is_fresh,
        "freshness_minutes": None if freshness_minutes is None else round(freshness_minutes, 1),
        "stale_limit_minutes": stale_limit,
        "is_stale": not is_fresh,
        "urgent_reasons": urgent, "review_reasons": review,
        "data_used": {"values": {k: v.get(k) for k in ("hr", "spo2", "sbp", "dbp", "temp", "rr", "glucose")},
                      "baseline": baseline,
                      "recorded_at": v.get("recorded_at"), "received_at": v.get("received_at")},
        "emergency_instructions": EMERGENCY_INSTRUCTIONS if level == "urgent_escalation" else [],
    }


def missing_observation_status(patient, last_recorded_at, now, config: Optional[dict] = None) -> dict:
    """Model D companion: has the expected observation window been missed?"""
    cfg = config or DEFAULT_EARLY_WARNING
    cadence_h = 24.0 / max(1, patient.readings_per_day or 4)
    mult = cfg.get("missing_observation_multiplier", 1.5)
    limit_h = cadence_h * mult
    if last_recorded_at is None:
        return {"is_missing": True, "hours_since_last": None, "limit_hours": round(limit_h, 2),
                "reason": "No observation recorded for this patient"}
    hrs = max(0.0, (now - last_recorded_at).total_seconds() / 3600.0)
    return {
        "is_missing": hrs > limit_h,
        "hours_since_last": round(hrs, 2),
        "limit_hours": round(limit_h, 2),
        "cadence_hours": round(cadence_h, 2),
        "reason": (f"No observation for {hrs:.1f} h (expected every {cadence_h:.1f} h; alert after {limit_h:.1f} h)"
                   if hrs > limit_h else "Monitoring cadence on track"),
    }
