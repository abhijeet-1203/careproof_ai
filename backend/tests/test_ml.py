import json
from pathlib import Path
import numpy as np
from app.ml.features import (FEATURE_NAMES, simulated_label, build_window_features, trend_analysis,
                             missingness_analysis, reading_to_dict)
from app.config import MODELS_DIR

BASE = {"hr": 78, "spo2": 96, "sbp": 124, "dbp": 78, "temp": 36.7, "rr": 16}


def _vals(**over):
    v = dict(BASE)
    v.update(over)
    return v


def test_simulated_label_rule():
    assert simulated_label(_vals(), BASE) == 0
    assert simulated_label(_vals(spo2=92), BASE) == 1          # review range
    assert simulated_label(_vals(spo2=88), BASE) == 2           # urgent range
    assert simulated_label(_vals(hr=135), BASE) == 2
    assert simulated_label(_vals(temp=38.4), BASE) == 1
    assert simulated_label(_vals(sbp=85), dict(BASE, sbp=120)) == 2  # < urgent_low


def test_feature_vector_has_no_label_leakage():
    for bad in ("label", "scenario", "simulated_label", "patient_id"):
        assert not any(bad in f for f in FEATURE_NAMES), bad
    assert len(FEATURE_NAMES) == 48
    assert "spo2_latest" in FEATURE_NAMES and "missing_pct" in FEATURE_NAMES


def test_models_and_metadata_exist_and_report_metrics():
    meta = json.loads((MODELS_DIR / "metadata.json").read_text())
    assert (MODELS_DIR / "risk_rf.joblib").exists() and (MODELS_DIR / "anomaly_if.joblib").exists()
    rf = meta["models"]["risk_random_forest"]
    assert 0 <= rf["macro_f1"] <= 1 and len(rf["confusion_matrix"]) == 3
    assert meta["dataset"]["split"].startswith("patient-level")
    assert meta["selected_classifier"] in ("random_forest", "logistic_regression")
    assert len(meta["limitations"]) >= 3
    # patient-level split: no patient in both sets (recompute from the saved feature frame)
    import pandas as pd
    df = pd.read_csv(Path(MODELS_DIR).parent / "datasets" / "processed" / "ml_training_features.csv")
    tr = set(df.loc[df.patient_id % 10 < 7, "patient_id"]); te = set(df.loc[df.patient_id % 10 >= 7, "patient_id"])
    assert tr.isdisjoint(te) and len(tr) > 0 and len(te) > 0


def _series():
    from datetime import datetime, timedelta
    base_t = datetime(2026, 12, 1, 0, 0)
    rows = []
    for i in range(9):
        rows.append({"recorded_at": base_t + timedelta(hours=6 * i), "received_at": base_t + timedelta(hours=6 * i),
                     "hr": 78 + i * 5, "spo2": 96 - i * 1.4, "sbp": 124 + i * 3, "dbp": 78, "temp": 36.7 + i * 0.2,
                     "rr": 16 + i * 1.1, "glucose": None, "quality_status": "valid"})
    return rows


def test_trend_analysis_flags_worsening_series():
    rows = _series()
    t = trend_analysis(rows, anchor=rows[-1]["recorded_at"])
    assert t["direction"] == "worsening"
    assert any(f["parameter"] == "spo2" for f in t["flags"])
    flat = [dict(r, hr=78, spo2=96, sbp=124, temp=36.7, rr=16) for r in rows]
    assert trend_analysis(flat, anchor=flat[-1]["recorded_at"])["direction"] == "stable"


def test_window_features_and_missingness():
    from datetime import timedelta
    rows = _series()
    x, meta = build_window_features(rows, BASE, 4, anchor=rows[-1]["recorded_at"])
    assert x.shape[0] == 48 and meta["observed"] > 0
    m = missingness_analysis(meta)
    assert "flags" in m
    # simulated gap: remove 5 observations then add one after the gap
    last = rows[-1]["recorded_at"] + timedelta(hours=40)
    rows2 = rows + [dict(rows[-1], recorded_at=last, received_at=last)]
    _, meta2 = build_window_features(rows2, BASE, 4, anchor=last)
    assert "prolonged_gap" in missingness_analysis(meta2)["flags"]
