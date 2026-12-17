# CareProof Standard v1.0 — proposed methodology

> **Status: PROPOSED.** Not independently validated, not a certification of hospital-grade care.
> Weights and thresholds are configurable and require qualified clinical review before real-world use.
> Implementation: `backend/app/services/careproof_engine.py`; configuration: `careproof_pillars`,
> `careproof_indicators` (editable in the CareProof Standard page by administrators).

## Pillars & indicators (default 20 points per pillar, 20 indicators)

| Pillar | Code | Indicator | Weight | Orientation | Critical | Required |
| --- | --- | --- | ---: | --- | --- | ---: |
| Patient Safety | SAF-01 | Infection prevention compliance | 5 | positive | no | 0.95 |
| | SAF-02 | Medication administration documentation (N/A when no medication) | 5 | positive | no | 0.95 |
| | SAF-03 | Patient identification verification | 5 | positive | no | 1.00 |
| | SAF-04 | Emergency preparedness & safety checks | 5 | positive | **yes** | 1.00 |
| Equipment Reliability | EQP-01 | Equipment registration completeness | 4 | positive | no | 1.00 |
| | EQP-02 | Calibration validity | 6 | positive | **yes** | 1.00 |
| | EQP-03 | Preventive maintenance on schedule | 4 | positive | no | 1.00 |
| | EQP-04 | Functional inspection & fault management | 6 | positive | **yes** | 1.00 |
| Caregiver Competency | CRG-01 | Verified qualifications | 5 | positive | **yes** | 1.00 |
| | CRG-02 | Mandatory training completion | 5 | positive | no | 1.00 |
| | CRG-03 | Validated practical skill assessment | 6 | positive | **yes** | 0.80 |
| | CRG-04 | Knowledge assessment (theory) | 4 | positive | no | 0.80 |
| Clinical Monitoring | MON-01 | Vital-sign monitoring adherence | 6 | positive | no | 0.90 |
| | MON-02 | Observation completeness | 5 | positive | no | 0.95 |
| | MON-03 | Data freshness & timeliness | 4 | positive | no | 0.95 |
| | MON-04 | Abnormal-reading response & escalation compliance | 5 | positive | **yes** | 0.90 |
| Outcomes & Experience | OUT-01 | Patient satisfaction (0–10 → /10) | 4 | positive | no | 0.80 |
| | OUT-02 | Documented adverse events | 4 | **negative** | no | 2 (count) |
| | OUT-03 | Unplanned hospital transfers | 4 | **negative** | no | 2 (count) |
| | OUT-04 | Care-plan adherence & continuity | 8 | positive | no | 0.90 |

## Evidence (computed from database rows over the 30-day assessment period)
- **SAF-01..04** — `care_process_records` (share of records meeting the criterion); SAF-02 N/A when no
  medication documentation field exists; SAF-04 requires kit check **and** checklist ≥ 80 %.
- **EQP-01** — share of assigned devices with complete registration data; if the care plan requires
  equipment and none is registered, evidence is **missing** (0 points). EQP-02 — valid calibration due
  date, calibration date ≤ 366 days old and a verified passed calibration service record. EQP-03 —
  future maintenance due date + verified preventive maintenance in the last 365 days. EQP-04 —
  operational status, inspection within 90 days, no open fault report. If no equipment is required or
  assigned → EQP indicators are N/A.
- **CRG-01** — at least one verified qualification of the assigned caregiver. CRG-02 — share of 9
  competency categories with non-expired training. CRG-03 — share of categories with a practical
  assessment that is validated, has a qualified assessor, is not expired and scores ≥ 70. CRG-04 —
  mean latest theory-quiz score / 100.
- **MON-01** — observations ÷ (readings_per_day × days). MON-02 — share of observations with every
  required parameter (glucose required only if present in baseline). MON-03 — share received within
  20 min of measurement. MON-04 — share of review/urgent alerts older than the 4 h response window
  acknowledged or resolved within 4 h (verified absence = 1.0). Monitoring indicators are N/A when
  the plan is paused/discharged and no observations exist.
- **OUT-01** — latest satisfaction / 10. OUT-02/03 — latest documented adverse events / unplanned
  transfers (inverse). OUT-04 — 0.6 × adherence + 0.4 × documentation completeness.
- Any indicator with no evidence → `evidence_status = missing`, **score 0**.

## Formula
```
positive:  ratio = clamp(observed / required, 0, 1)
negative:  ratio = clamp(1 - observed / required, 0, 1)   # 0 events = full points
score    = round(ratio × indicator_weight, 3)
pillar   = (Σ applicable indicator scores / Σ applicable indicator weights) × pillar_weight
total    = (Σ included pillar scores / Σ included pillar weights) × 100
evidence_completeness = weight(verified or partial) / weight(all applicable indicators)
```
- N/A indicators are excluded and pillar weight is redistributed proportionally.
- Pillars with no applicable indicators are excluded; the total is rescaled to 100.
- **Critical safety gate:** any critical indicator with `score < 0.5 × weight` → `gate_status = blocked`;
  the provisional band becomes "Critical safety gate BLOCKED — … (NOT a certification)". Critical
  indicators: SAF-04, EQP-02, EQP-04, CRG-01, CRG-03, MON-04.
- **Provisional bands (gate passed):** ≥85 Band A (meets proposed threshold), 70–84.9 Band B
  (partially meets), 50–69.9 Band C (below), <50 Band D (well below). All bands state "NOT a certification".
- Recommendations are generated for every applicable indicator below 90 % or with missing evidence.
- Every assessment stores indicator-level observed/required/ratio/score/evidence status/sources/note,
  pillar scores, evidence completeness, critical failures, recommendations, methodology version,
  data source and author.

## Worked example (from the seeded demo dataset)
A patient with 12 care records where 11 verified identity (SAF-03: 11/12=0.917 × 5 = 4.58), 3 of 4
devices calibrated (EQP-02: 3/4 × 6 = 4.5), no adverse events (OUT-02: 0/2 → 1.0 × 4 = 4.0) etc.
Across the 100 synthetic patients the engine produces ≈63 gate-passed and ≈37 gate-blocked
assessments, mean total ≈84.3 (strong tier ≈93, average ≈85, poor ≈64) — the spread is driven by the
latent simulation variable and demonstrates that the engine discriminates evidence quality.

## Known limitations
- Thresholds and weights are expert-proposed starting points, not validated standards.
- A 30-day window may be short for outcome indicators; missing records lower scores (intentional).
- Evidence depends on documentation quality; under-documentation is indistinguishable from poor care
  in this framework, which is itself a finding to report.
- No certification, accreditation or regulatory claim is made.
