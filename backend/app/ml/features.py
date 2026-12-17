"""Feature engineering, simulated-label rules and rule-based trend/missingness analysis.

IMPORTANT: all thresholds in this module are operational SIMULATION rules used to generate
simulated labels for the synthetic demo dataset. They are NOT medically validated thresholds.
"""
from datetime import timedelta
from typing import List, Dict, Tuple, Optional
import numpy as np

PARAMS = ["hr", "spo2", "sbp", "dbp", "temp", "rr", "glucose"]
PARAM_UNITS = {"hr": "bpm", "spo2": "%", "sbp": "mmHg", "dbp": "mmHg", "temp": "C", "rr": "breaths/min", "glucose": "mg/dL"}
LOOKBACK_HOURS = 24.0
TREND_LOOKBACK_HOURS = 48.0
FEATURE_NAMES: List[str] = []
for _p in PARAMS:
    FEATURE_NAMES += [f"{_p}_latest", f"{_p}_delta", f"{_p}_min", f"{_p}_max", f"{_p}_mean", f"{_p}_slope"]
FEATURE_NAMES += ["missing_pct", "max_gap_hours", "delayed_ratio", "suspect_ratio", "observed_count", "glucose_measured"]

FEATURE_LABELS = {
    "hr_latest": "Latest heart rate", "spo2_latest": "Latest SpO2", "sbp_latest": "Latest systolic BP",
    "dbp_latest": "Latest diastolic BP", "temp_latest": "Latest temperature", "rr_latest": "Latest respiratory rate",
    "glucose_latest": "Latest blood glucose",
}


def reading_to_dict(r) -> dict:
    return {
        "recorded_at": r.recorded_at, "received_at": r.received_at,
        "hr": r.hr, "spo2": r.spo2, "sbp": r.sbp, "dbp": r.dbp, "temp": r.temp, "rr": r.rr, "glucose": r.glucose,
        "quality_status": getattr(r, "quality_status", "valid") or "valid",
        "scenario": getattr(r, "scenario", "normal") or "normal",
        "id": getattr(r, "id", None), "source": getattr(r, "source", None),
    }


def simulated_label(vals: dict, baseline: dict) -> int:
    """Simulation rule used ONLY to create synthetic training labels.

    Returns 2 = simulated urgent escalation review, 1 = simulated clinical review,
    0 = simulated normal monitoring. These are synthetic labels, not clinical diagnoses.
    """
    def g(k):
        return vals.get(k)

    def delta(k):
        a, b = g(k), (baseline or {}).get(k)
        return (a - b) if (a is not None and b is not None) else None

    urgent = False
    review = False
    checks_urgent = [
        (g("spo2") is not None and g("spo2") < 90), (g("hr") is not None and (g("hr") < 45 or g("hr") > 130)),
        (g("sbp") is not None and (g("sbp") < 85 or g("sbp") > 180)), (g("dbp") is not None and g("dbp") > 120),
        (g("temp") is not None and (g("temp") >= 39.5 or g("temp") < 35.0)),
        (g("rr") is not None and (g("rr") < 8 or g("rr") > 30)),
        (g("glucose") is not None and (g("glucose") < 54 or g("glucose") > 400)),
        (delta("spo2") is not None and delta("spo2") <= -6), (delta("sbp") is not None and delta("sbp") <= -30),
    ]
    urgent = any(checks_urgent)
    checks_review = [
        (g("spo2") is not None and g("spo2") < 94), (g("hr") is not None and (g("hr") < 55 or g("hr") > 110)),
        (g("sbp") is not None and (g("sbp") < 100 or g("sbp") > 150)), (g("dbp") is not None and g("dbp") > 95),
        (g("temp") is not None and g("temp") >= 38.0), (g("rr") is not None and (g("rr") < 10 or g("rr") > 22)),
        (g("glucose") is not None and (g("glucose") < 70 or g("glucose") > 250)),
        (delta("spo2") is not None and delta("spo2") <= -3), (delta("hr") is not None and delta("hr") >= 20),
        (delta("sbp") is not None and delta("sbp") >= 25), (delta("temp") is not None and delta("temp") >= 1.2),
        (delta("rr") is not None and delta("rr") >= 5),
    ]
    review = any(checks_review)
    return 2 if urgent else (1 if review else 0)


def _slope_per_hour(ts: List[float], vals: List[float]) -> float:
    if len(vals) < 2:
        return 0.0
    t = np.asarray(ts, dtype=float)
    v = np.asarray(vals, dtype=float)
    t = t - t[0]
    denom = float((t * t).sum())
    if denom == 0:
        return 0.0
    return float((t * (v - v.mean())).sum() / denom)


def build_window_features(readings: List[dict], baseline: dict, readings_per_day: int,
                          anchor=None, lookback_hours: float = LOOKBACK_HOURS,
                          delay_tolerance_min: float = 20.0) -> Tuple[np.ndarray, dict]:
    """Compute the model feature vector for the window ending at `anchor`.

    `readings` must be dicts sorted ascending by recorded_at and contain only rows at/before anchor.
    Missing values stay missing (never imputed as a real reading): zero-filled with explicit
    missingness indicators in the feature vector.
    """
    baseline = baseline or {}
    if not readings:
        return np.zeros(len(FEATURE_NAMES), dtype=float), {
            "window_start": None, "window_end": anchor, "observed": 0}
    if anchor is None:
        anchor = readings[-1]["recorded_at"]
    start = anchor - timedelta(hours=lookback_hours)
    win = [r for r in readings if start <= r["recorded_at"] <= anchor]

    # Gaps: include the gap from window start to first reading and last reading to anchor.
    times = [start] + [r["recorded_at"] for r in win] + [anchor]
    gaps = [(times[i + 1] - times[i]).total_seconds() / 3600.0 for i in range(len(times) - 1)]
    max_gap = max(gaps) if gaps else lookback_hours
    expected = max(1.0, readings_per_day * lookback_hours / 24.0)
    observed = len(win)
    missing_pct = max(0.0, min(1.0, 1.0 - observed / expected))
    delayed = 0
    for r in win:
        recorded, received = r.get("recorded_at"), r.get("received_at")
        if recorded and received and (received - recorded).total_seconds() / 60.0 > delay_tolerance_min:
            delayed += 1
    delayed_ratio = delayed / observed if observed else 0.0
    suspect = sum(1 for r in win if (r.get("quality_status") or "valid") != "valid")
    suspect_ratio = suspect / observed if observed else 0.0

    feats: List[float] = []
    ts_hours = [((r["recorded_at"] - anchor).total_seconds() / 3600.0) for r in win]
    glucose_measured = 0.0
    for p in PARAMS:
        vals = [(t, r.get(p)) for t, r in zip(ts_hours, win) if r.get(p) is not None]
        latest = vals[-1][1] if vals else None
        base = baseline.get(p)
        if p == "glucose" and vals:
            glucose_measured = 1.0
        if latest is None:
            feats += [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
            continue
        vlist = [v for _, v in vals]
        delta = (latest - base) if base is not None else 0.0
        slope = _slope_per_hour([t for t, _ in vals], vlist) if len(vlist) >= 2 else 0.0
        feats += [float(latest), float(delta), float(min(vlist)), float(max(vlist)), float(np.mean(vlist)), float(slope)]
    feats += [missing_pct, max_gap, delayed_ratio, suspect_ratio, float(observed), glucose_measured]

    latest_row = win[-1] if win else None
    gap_before = None
    if len(readings) >= 2 and readings[-1]["recorded_at"] == anchor:
        gap_before = round((anchor - readings[-2]["recorded_at"]).total_seconds() / 3600.0, 2)
    meta = {
        "gap_before_latest_hours": gap_before,
        "window_start": start, "window_end": anchor, "observed": observed, "expected": round(expected, 2),
        "missing_pct": round(missing_pct, 3), "max_gap_hours": round(max_gap, 2),
        "delayed_ratio": round(delayed_ratio, 3), "suspect_ratio": round(suspect_ratio, 3),
        "delayed_count": delayed, "suspect_count": suspect,
        "cadence_hours": round(24.0 / max(1, readings_per_day), 2),
        "latest_reading": latest_row, "values": {p: (latest_row or {}).get(p) for p in PARAMS} if latest_row else {},
    }
    return np.asarray(feats, dtype=float), meta


# Rule-based trend thresholds (per hour slope) - operational signals, not clinical validated thresholds.
TREND_RULES = {
    # slope threshold (per hour over the 48h window) AND minimum total change in the window
    "spo2": {"worse_below": -0.04, "min_worse_change": -2.0, "better_above": 0.04, "min_better_change": 2.5},
    "hr": {"worse_above": 0.25, "min_worse_change": 10.0, "better_below": -0.25, "min_better_change": -10.0},
    "sbp": {"worse_above": 0.2, "min_worse_change": 8.0, "better_below": -0.2, "min_better_change": -8.0},
    "dbp": {"worse_above": 0.18, "min_worse_change": 6.0, "better_below": -0.15, "min_better_change": -6.0},
    "temp": {"worse_above": 0.01, "min_worse_change": 0.4, "better_below": -0.012, "min_better_change": -0.5},
    "rr": {"worse_above": 0.055, "min_worse_change": 2.0, "better_below": -0.06, "min_better_change": -2.0},
    "glucose": {"worse_above": 1.2, "min_worse_change": 40.0, "better_below": -1.0, "min_better_change": -30.0},
}


def trend_analysis(readings: List[dict], anchor=None, lookback_hours: float = TREND_LOOKBACK_HOURS) -> dict:
    """Model C - trend analysis over the lookback window (slope per hour)."""
    if not readings:
        return {"direction": "stable", "flags": [], "slopes": {}}
    if anchor is None:
        anchor = readings[-1]["recorded_at"]
    start = anchor - timedelta(hours=lookback_hours)
    win = [r for r in readings if start <= r["recorded_at"] <= anchor and r is not None]
    anchor_h = lambda r: (r["recorded_at"] - anchor).total_seconds() / 3600.0
    flags, slopes = [], {}
    worsening = improving = 0
    for p, rules in TREND_RULES.items():
        vals = [(anchor_h(r), r.get(p)) for r in win if r.get(p) is not None]
        if len(vals) < 3:
            slopes[p] = None
            continue
        s = _slope_per_hour([t for t, _ in vals], [v for _, v in vals])
        change = vals[-1][1] - vals[0][1]
        slopes[p] = round(s, 3)
        if "worse_above" in rules and s >= rules["worse_above"] and change >= rules["min_worse_change"]:
            flags.append({"parameter": p, "direction": "rising", "slope_per_hour": round(s, 3),
                          "change": round(change, 2), "rule": f"slope >= {rules['worse_above']} /h and change >= {rules['min_worse_change']}"})
            worsening += 1
        elif "worse_below" in rules and s <= rules["worse_below"] and change <= rules["min_worse_change"]:
            flags.append({"parameter": p, "direction": "falling", "slope_per_hour": round(s, 3),
                          "change": round(change, 2), "rule": f"slope <= {rules['worse_below']} /h and change <= {rules['min_worse_change']}"})
            worsening += 1
        elif "better_above" in rules and s >= rules["better_above"] and change >= rules["min_better_change"]:
            improving += 1
        elif "better_below" in rules and s <= rules["better_below"] and change <= rules["min_better_change"]:
            improving += 1
    direction = "worsening" if worsening > improving else ("improving" if improving > worsening else "stable")
    return {"direction": direction, "flags": flags, "slopes": slopes}


def missingness_analysis(meta: dict) -> dict:
    """Model D - monitoring gap / delay / quality analysis from window meta."""
    flags = []
    if meta.get("missing_pct", 0) >= 0.25:
        flags.append("monitoring_gap")
    gap_before = meta.get("gap_before_latest_hours")
    if gap_before is not None and gap_before > 1.6 * meta.get("cadence_hours", 6):
        flags.append("prolonged_gap")
    if meta.get("delayed_ratio", 0) >= 0.2:
        flags.append("delayed_readings")
    if meta.get("suspect_ratio", 0) >= 0.2:
        flags.append("suspect_quality_readings")
    return {
        "missing_pct": meta.get("missing_pct", 0), "expected": meta.get("expected", 0),
        "observed": meta.get("observed", 0), "max_gap_hours": meta.get("max_gap_hours", 0),
        "delayed_ratio": meta.get("delayed_ratio", 0), "suspect_ratio": meta.get("suspect_ratio", 0),
        "flags": flags,
    }
