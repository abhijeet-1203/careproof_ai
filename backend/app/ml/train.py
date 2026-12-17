"""Train and evaluate the CareProof AI models on the synthetic dataset (Stage-1 style demo data).

Models:
  A. IsolationForest          - unusual observation windows (unsupervised)
  B. RandomForestClassifier   - simulated risk category (normal / review / urgent)
     LogisticRegression       - interpretable baseline comparison
  C. Rule-based trend slopes  - evaluated against labelled synthetic gradual-deterioration spans
  D. Missingness / delay rules- evaluated against injected synthetic gaps and delays

All metrics are measured on SYNTHETIC data and say nothing about clinical accuracy.
"""
import json, sys, time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (accuracy_score, precision_recall_fscore_support, confusion_matrix,
                             roc_auc_score, precision_score, recall_score)

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.config import MODELS_DIR, DATASETS_DIR, MODEL_VERSION, METHODOLOGY_VERSION
from app.database import SessionLocal
from app.models import Patient, VitalReading
from app.ml.features import (FEATURE_NAMES, PARAMS, build_window_features, reading_to_dict,
                             trend_analysis, missingness_analysis)
from app.security import utcnow

CLASS_NAMES = ["normal", "review", "urgent"]
ANOMALY_SCENARIOS = {"sudden_change", "measurement_error"}


def build_training_frame(db):
    patients = db.query(Patient).order_by(Patient.id).all()
    rows = []
    for p in patients:
        readings = (db.query(VitalReading).filter(VitalReading.patient_id == p.id,
                                                   VitalReading.source == "monitoring_record")
                    .order_by(VitalReading.recorded_at).all())
        if not readings:
            continue
        dicts = []
        for r in readings:
            d = reading_to_dict(r)
            d["simulated_label"] = r.simulated_label
            dicts.append(d)
        baseline = p.baseline_vitals or {}
        for i in range(2, len(dicts)):
            d = dicts[i]
            x, meta = build_window_features(dicts[:i + 1], baseline, p.readings_per_day, anchor=d["recorded_at"])
            trend = trend_analysis(dicts[:i + 1], anchor=d["recorded_at"])
            miss = missingness_analysis(meta)
            prev5 = dicts[max(0, i - 4):i + 1]
            trend_truth = 1 if (d["scenario"] == "gradual_deterioration" and
                                sum(1 for q in prev5 if q["scenario"] == "gradual_deterioration") >= 3) else 0
            gap_truth = 1 if d["scenario"] == "post_gap" else 0
            row = dict(zip(FEATURE_NAMES, [float(v) for v in x]))
            row.update({
                "patient_id": p.id, "reading_id": d.get("id"), "recorded_at": d["recorded_at"].isoformat(),
                "label": int(d["simulated_label"]) if d.get("simulated_label") is not None else None,
                "scenario": d["scenario"],
                "trend_truth": trend_truth, "trend_pred": 1 if trend["direction"] == "worsening" else 0,
                "gap_truth": gap_truth,
                "gap_pred": 1 if "prolonged_gap" in miss["flags"] else 0,
                "delay_pred": 1 if "delayed_readings" in miss["flags"] else 0,
            })
            rows.append(row)
    return pd.DataFrame(rows)


def _cls_metrics(y_true, y_pred, y_prob=None):
    labels = [0, 1, 2]
    prec, rec, f1, sup = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    out = {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_precision": round(float(np.mean(prec)), 4),
        "macro_recall": round(float(np.mean(rec)), 4),
        "macro_f1": round(float(np.mean(f1)), 4),
        "per_class": {CLASS_NAMES[i]: {"precision": round(float(prec[i]), 4), "recall": round(float(rec[i]), 4),
                                        "f1": round(float(f1[i]), 4), "support": int(sup[i])} for i in range(3)},
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        "confusion_matrix_labels": CLASS_NAMES,
    }
    if y_prob is not None:
        try:
            out["roc_auc_ovr_macro"] = round(float(roc_auc_score(y_true, y_prob, multi_class="ovr", labels=labels)), 4)
        except Exception:
            out["roc_auc_ovr_macro"] = None
    return out


def _detection_metrics(truth, pred):
    tp = int(((truth == 1) & (pred == 1)).sum()); fp = int(((truth == 0) & (pred == 1)).sum())
    fn = int(((truth == 1) & (pred == 0)).sum()); tn = int(((truth == 0) & (pred == 0)).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4),
            "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
            "false_positive_rate": round(fp / (fp + tn), 4) if fp + tn else 0.0,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def train():
    started = time.time()
    db = SessionLocal()
    try:
        df = build_training_frame(db)
    finally:
        db.close()
    if df.empty:
        raise RuntimeError("No synthetic readings found. Run `python -m app.seed` first.")
    frames_dir = DATASETS_DIR / "processed"
    frames_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(frames_dir / "ml_training_features.csv", index=False)

    train_mask = (df["patient_id"] % 10) < 7          # patient-level split: no patient in both sets
    test_mask = ~train_mask
    X = df[FEATURE_NAMES].astype(float).values
    y = df["label"].astype(int).values
    X_tr, y_tr = X[train_mask.values], y[train_mask.values]
    X_te, y_te = X[test_mask.values], y[test_mask.values]
    df_te = df[test_mask.values].reset_index(drop=True)

    logreg = Pipeline([("scaler", StandardScaler()),
                       ("clf", LogisticRegression(max_iter=3000, class_weight="balanced", random_state=42))])
    logreg.fit(X_tr, y_tr)
    lr_prob = logreg.predict_proba(X_te)
    lr_pred = logreg.predict(X_te)
    lr_metrics = _cls_metrics(y_te, lr_pred, lr_prob)

    rf = RandomForestClassifier(n_estimators=250, max_depth=10, min_samples_leaf=3,
                                class_weight="balanced_subsample", random_state=42, n_jobs=1)
    rf.fit(X_tr, y_tr)
    rf_prob = rf.predict_proba(X_te)
    rf_pred = rf.predict(X_te)
    rf_metrics = _cls_metrics(y_te, rf_pred, rf_prob)

    iso = IsolationForest(n_estimators=200, contamination=0.015, random_state=42, n_jobs=1)
    iso.fit(X_tr)
    iso_scores = iso.score_samples(X_te)
    iso_flag = (iso.decision_function(X_te) < 0).astype(int)
    anom_truth = ((y_te == 2) | df_te["scenario"].isin(ANOMALY_SCENARIOS).values).astype(int)
    iso_metrics = _detection_metrics(anom_truth, iso_flag)

    # detection delay on gradual/sudden scenario runs in the test set
    delays = []
    for pid, grp in df_te.groupby("patient_id"):
        run = []
        for idx, row in grp.iterrows():
            if row["scenario"] in ("gradual_deterioration", "sudden_change"):
                run.append(idx)
            else:
                if len(run) >= 3:
                    seg = grp.loc[run]
                    first_true = next((k for k, (_, r) in enumerate(seg.iterrows()) if int(r["label"]) >= 1), None)
                    first_pred = next((k for k, (_, r) in enumerate(seg.iterrows()) if int(rf_pred[int(r.name) - 0]) >= 1), None)
                    if first_true is not None and first_pred is not None:
                        delays.append(max(0, first_pred - first_true))
                run = []
        if len(run) >= 3:
            seg = grp.loc[run]
            first_true = next((k for k, (_, r) in enumerate(seg.iterrows()) if int(r["label"]) >= 1), None)
            first_pred = next((k for k, (_, r) in enumerate(seg.iterrows()) if int(rf_pred[int(r.name)]) >= 1), None)
            if first_true is not None and first_pred is not None:
                delays.append(max(0, first_pred - first_true))

    # Model C trend evaluation: normal vs gradual-deterioration windows (test rows)
    tsub = df_te[df_te["scenario"].isin(["normal", "gradual_deterioration"]) & (df_te["observed_count"] >= 3)]
    trend_metrics = _detection_metrics(tsub["trend_truth"].values.astype(int), tsub["trend_pred"].values.astype(int))
    # Model D missingness evaluation: injected post-gap rows vs the rest; delayed rows vs the rest
    gap_metrics = _detection_metrics(df_te["gap_truth"].values.astype(int), df_te["gap_pred"].values.astype(int))
    delay_truth = (df_te["scenario"] == "delayed").astype(int).values
    delay_metrics = _detection_metrics(delay_truth, df_te["delay_pred"].values.astype(int))

    selected = "random_forest" if rf_metrics["macro_f1"] >= lr_metrics["macro_f1"] else "logistic_regression"
    importances = sorted(
        [{"feature": f, "importance": round(float(v), 5)} for f, v in zip(FEATURE_NAMES, rf.feature_importances_)],
        key=lambda x: -x["importance"])

    metadata = {
        "model_version": MODEL_VERSION,
        "trained_at": utcnow().isoformat() + "Z",
        "methodology_version": METHODOLOGY_VERSION,
        "dataset": {
            "name": "vitals_observations_v1", "rows": int(len(df)), "patients": int(df["patient_id"].nunique()),
            "train_rows": int(train_mask.sum()), "test_rows": int(test_mask.sum()),
            "train_patients": int(df.loc[train_mask, "patient_id"].nunique()),
            "test_patients": int(df.loc[test_mask.values, "patient_id"].nunique()),
            "split": "patient-level (patient_id mod 10 < 7 -> train), no patient appears in both sets",
            "class_balance": {CLASS_NAMES[k]: int(v) for k, v in zip(*np.unique(y, return_counts=True))},
            "label_source": "Operational reference labels generated by app.ml.features.simulated_label() from documented operational rules; not clinical labels",
        },
        "features": FEATURE_NAMES,
        "feature_importance": importances[:15],
        "models": {
            "risk_random_forest": {**rf_metrics, "n_estimators": 250, "max_depth": 10},
            "risk_logistic_regression": lr_metrics,
            "anomaly_isolation_forest": {**iso_metrics, "contamination": 0.015,
                                         "ground_truth_definition": "reference label == urgent OR scenario in {sudden_change, measurement_error}"},
        },
        "trend_model": {**trend_metrics,
                        "method": "slope per hour over 24h window; parameter-specific operational thresholds (app.ml.features.TREND_RULES)",
                        "ground_truth": "reference gradual-deterioration spans vs normal rows in the test set (windows with >= 3 observations only)",
                        "evaluated_windows": int(len(tsub)), "positive_windows": int(tsub["trend_truth"].sum())},
        "missingness_model": {"gap_detection": gap_metrics, "delay_detection": delay_metrics,
                              "method": "expected observations from care-plan cadence vs observed; gap > 1.6x cadence; delay ratio >= 0.2"},
        "detection_delay_observations": {"mean_readings": round(float(np.mean(delays)), 2) if delays else None,
                                         "runs_evaluated": len(delays)},
        "selected_classifier": selected,
        "limitations": [
            "Trained and evaluated on the platform monitoring dataset generated from operational rules; no clinical accuracy is claimed.",
            "Reference labels come from the operational rule set used for the dataset, so classifier performance is an internal consistency check, not external validity.",
            "IsolationForest anomaly precision/recall are measured against a rule-defined anomaly reference.",
            "Thresholds and weights are configurable and must be reviewed by qualified clinicians before any real-world use.",
            "Not a medical device; outputs are decision-support signals only.",
        ],
        "training_seconds": round(time.time() - started, 2),
    }

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(rf, MODELS_DIR / "risk_rf.joblib")
    joblib.dump(logreg, MODELS_DIR / "risk_logreg.joblib")
    joblib.dump(iso, MODELS_DIR / "anomaly_if.joblib")
    (MODELS_DIR / "metadata.json").write_text(json.dumps(metadata, indent=2))
    (DATASETS_DIR / "synthetic" / "ml_training_summary.json").write_text(json.dumps({
        "rows": int(len(df)), "class_balance": metadata["dataset"]["class_balance"],
        "selected_classifier": selected, "rf_macro_f1": rf_metrics["macro_f1"], "lr_macro_f1": lr_metrics["macro_f1"],
    }, indent=2))
    return metadata


if __name__ == "__main__":
    meta = train()
    print(json.dumps({"selected": meta["selected_classifier"], "rows": meta["dataset"]["rows"],
                      "rf": meta["models"]["risk_random_forest"]["macro_f1"],
                      "lr": meta["models"]["risk_logistic_regression"]["macro_f1"],
                      "anomaly": meta["models"]["anomaly_isolation_forest"],
                      "trend": meta["trend_model"], "seconds": meta["training_seconds"]}, indent=2, default=str))
