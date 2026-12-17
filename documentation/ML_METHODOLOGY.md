# ML methodology (synthetic demonstration only)

> All models are trained and evaluated on **synthetic data** with **simulated labels**. Metrics measure
> internal consistency on that simulated task. **No clinical accuracy is claimed.** Outputs are
> decision-support signals, not diagnoses or predictions of certain deterioration.

## Pipeline (backend/app/ml/)
1. `features.py` — `build_window_features()` produces a fixed 48-dimensional vector per observation
   window (24 h default): for each of hr, spo2, sbp, dbp, temp, rr, glucose → latest value, change from
   baseline, min, max, mean, slope per hour (least squares); plus missing %, longest gap, delayed
   ratio, suspect-quality ratio, observed count, glucose-measured flag. No label/scenario columns are
   inputs (tests assert this).
2. `features.py::simulated_label()` — SIMULATION rule (documented thresholds, not clinical):
   urgent if SpO₂ < 90, HR < 45 or > 130, SBP < 85 or > 180, DBP > 120, temp ≥ 39.5 or < 35.0,
   RR < 8 or > 30, glucose < 54 or > 400, or SpO₂ drop ≥ 6 / SBP drop ≥ 30 from baseline;
   review if SpO₂ < 94, HR < 55 or > 110, SBP < 100 or > 150, DBP > 95, temp ≥ 38.0,
   RR < 10 or > 22, glucose < 70 or > 250, or deltas (SpO₂ ≤ −3, HR ≥ +20, SBP ≥ +25, temp ≥ +1.2, RR ≥ +5).
3. `train.py` — builds the feature frame from `monitoring_record` observations, applies a **patient-level
   split** (`patient_id % 10 < 7` → train) so no patient appears in both sets, trains/evaluates, writes
   `models/*.joblib` and `models/metadata.json`, and the feature frame to
   `datasets/processed/ml_training_features.csv`.
4. `predict.py` — inference: `analyze_patient()` builds the latest window, classifies, explains
   (SHAP TreeExplainer; fallback = importance × deviation, recorded as `shap_method`), stores a
   `risk_assessments` row and creates a deduplicated alert for review/urgent signals. The simulator
   uses a fast path without SHAP.

## Models
| Model | Task | Why |
| --- | --- | --- |
| IsolationForest (200 trees, contamination 0.015) | unusual observation windows (unsupervised) | no labels needed for "odd window" detection |
| RandomForest (250 trees, depth 10) | 3-class simulated risk category | handles non-linear feature interactions; selected classifier |
| LogisticRegression (balanced, standardized) | interpretable baseline comparison | model comparison; simpler is preferred when adequate |
| Trend rules (48 h slope + magnitude thresholds) | gradual deterioration | interpretable; evaluated on simulated deterioration spans |
| Missingness rules (cadence, gap, delay, suspect quality) | monitoring adherence/quality | deterministic, transparent |

Risk level from RandomForest: `urgent` if P(urgent) ≥ 0.5; else `review` if P(review)+P(urgent) ≥ 0.5;
else `normal`. Risk score = P(urgent) + 0.5 × P(review).

## Measured results (synthetic data — v1.0.0, see models/metadata.json)
- Dataset: 4,811 windows, 45 patients; split 3,342 train rows / 33 patients vs 1,469 test rows / 12 patients;
  class balance normal 4,236 · review 539 · urgent 36.
- RandomForest: accuracy 0.9891, macro precision 0.9940, macro recall 0.9473, macro F1 0.9697, ROC-AUC (OvR) 0.9998.
- LogisticRegression: accuracy 0.8584, macro F1 0.8277, ROC-AUC (OvR) 0.9604.
- IsolationForest (anomaly truth = simulated urgent OR sudden-change/measurement-error scenario):
  precision 0.2800, recall 1.0000, F1 0.4375, false-positive rate 0.0247, TP 14 / FP 36.
- Trend rules: evaluated on 1,420 normal/deterioration test windows (20 positive) → precision 0.80, recall 0.60, F1 0.6857.
  Detection delay on runs ≥ 3 readings: mean 0.0 readings (2 runs).
- Missingness rules: gap detection precision/recall/F1 = 1.0/1.0/1.0 (2 post-gap rows);
  delayed detection 1.0/1.0/1.0 (16 delayed rows).
- Feature importance (RF): SpO₂ latest (0.193), SpO₂ min (0.130), SpO₂ delta (0.106), SpO₂ mean (0.099), RR delta (0.052), SpO₂ slope (0.051).

## Limitations (also stored in metadata)
- Simulated labels come from the same heuristic families used to generate the data → performance is an
  internal consistency check, not external validity or clinical accuracy.
- Urgent class is rare (36/4811) — per-class metrics for urgent are unstable.
- IsolationForest unsupervised precision is low (flagged windows outnumber the simulation-defined anomalies).
- Synthetic data cannot represent real physiology, artifacts, or documentation behaviour.
- Thresholds and weights must be reviewed by qualified clinicians before any real-world use; the system
  is not a medical device.
