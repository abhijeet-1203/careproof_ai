"""PDF and CSV report generation for the 8 CareProof report types."""
import csv, io, json, uuid
from datetime import datetime, timedelta
from xml.sax.saxutils import escape
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func

from ..config import REPORTS_DIR, DATASET_NOTICE, METHODOLOGY_VERSION, MODEL_VERSION
from ..models import (Patient, VitalReading, RiskAssessment, Alert, CareProofAssessment, Equipment,
                      EquipmentService, Caregiver, Incident, OutcomeRecord, User, ReportRecord,
                      ResearchEvidence, CareProofPillar, SystemSetting)
from ..security import utcnow
from ..ml.features import PARAMS
from .competency import caregiver_competency

REPORT_TYPES = {
    "patient_monitoring": "Patient monitoring report",
    "patient_risk_history": "Patient risk history",
    "careproof_assessment": "CareProof assessment report",
    "equipment_safety": "Equipment safety report",
    "caregiver_competency": "Caregiver competency report",
    "incident_investigation": "Incident investigation report",
    "monthly_quality": "Monthly quality report",
    "research_pilot_analysis": "Research pilot analysis",
}

METHODOLOGY = {
    "patient_monitoring": "Descriptive summary of recorded observations, monitoring adherence vs the care-plan cadence, alert history and latest risk-model output.",
    "patient_risk_history": "Chronological list of stored risk-model assessments (RandomForest classifier + IsolationForest anomaly score + trend and missingness rules).",
    "careproof_assessment": "CareProof Standard v1.0 (proposed): 5 pillars, weighted indicators, observed/required scoring, inverse scoring for negative indicators, missing evidence = 0, critical safety gates.",
    "equipment_safety": "Equipment register status derived from verified calibration, preventive maintenance, inspection and fault records.",
    "caregiver_competency": "Competency = mean over 9 categories of 40% theory + 60% validated practical (only current, validated practical assessments by a qualified assessor count).",
    "incident_investigation": "Structured incident record with escalation status, root cause and preventive action fields.",
    "monthly_quality": "Aggregated quality indicators across patients, CareProof assessments, equipment, alerts and incidents for the selected period.",
    "research_pilot_analysis": "Descriptive pilot analysis on the platform monitoring dataset: data quality, indicator calculation, score distribution, risk detection, equipment compliance, caregiver competency and associations. Not clinical research findings.",
}

COMMON_LIMITATIONS = [
    "Decision-support prototype: outputs support, and do not replace, qualified clinical judgement.",
    "The CareProof Standard is a proposed framework and has not been independently validated; it is not a certification.",
    "ML outputs are decision-support signals; no clinical accuracy is claimed.",
    "Associations reported here are not evidence of causation.",
]


def _sec(heading: str, paragraphs: Optional[List[str]] = None, table: Optional[Dict[str, Any]] = None) -> dict:
    return {"heading": heading, "paragraphs": paragraphs or [], "table": table}


def _tbl(columns: List[str], rows: List[List[Any]]) -> dict:
    return {"columns": columns, "rows": [[("" if c is None else str(c)) for c in r] for r in rows]}


def _dataset_type(db: Session) -> str:
    live = db.query(VitalReading).filter(VitalReading.source.in_(["device_stream", "manual", "device_api"])).count()
    return "Monitoring dataset (records + device observations)" if live else "Monitoring dataset (records)"


def _references(db: Session, categories: List[str], limit: int = 4) -> List[str]:
    rows = db.query(ResearchEvidence).filter(ResearchEvidence.category.in_(categories)).limit(limit).all()
    return [f"{r.ref_code}: {r.authors or r.journal_or_org} ({r.year}). {r.title}. {r.doi_or_url or ''}".strip() for r in rows]


def _meta(db: Session, report_id: str, user: User, dataset_type: Optional[str] = None,
          data_completeness: str = "", limitations: Optional[List[str]] = None) -> dict:
    return {
        "report_id": report_id, "generated_at": utcnow().isoformat() + "Z",
        "generated_by": f"{user.name} ({user.email}) [{user.role}]",
        "dataset_type": dataset_type or _dataset_type(db),
        "methodology_version": METHODOLOGY_VERSION, "model_version": MODEL_VERSION,
        "data_completeness": data_completeness or "See sections",
        "limitations": limitations or COMMON_LIMITATIONS,
        "notice": DATASET_NOTICE,
    }


def _patient_row(p: Patient, user: User) -> str:
    if user.role == "researcher":
        return f"{p.code} (de-identified participant)"
    return f"{p.code} - {p.name}"


# ---------------------------------------------------------------- builders
def build_patient_monitoring(db: Session, user: User, patient: Patient, params: dict, report_id: str):
    days = int(params.get("days", 7))
    end = utcnow(); start = end - timedelta(days=days)
    rows = db.query(VitalReading).filter(VitalReading.patient_id == patient.id, VitalReading.recorded_at >= start,
                                         VitalReading.recorded_at <= end).order_by(VitalReading.recorded_at).all()
    expected = max(1, (patient.readings_per_day or 4) * days)
    delayed = sum(1 for r in rows if r.received_at and (r.received_at - r.recorded_at).total_seconds() / 60 > 20)
    b = patient.baseline_vitals or {}
    latest = rows[-1] if rows else None
    comp = round(len(rows) / expected, 3) if expected else 0

    latest_tbl = _tbl(["Parameter", "Latest", "Baseline", "Unit", "Rule flag"], [
        [k.upper() if k != "spo2" else "SpO2", (getattr(latest, k) if latest else None), b.get(k),
         {"hr": "bpm", "spo2": "%", "sbp": "mmHg", "dbp": "mmHg", "temp": "C", "rr": "/min", "glucose": "mg/dL"}[k],
         "abnormal" if latest and getattr(latest, k) is not None and latest.simulated_label and latest.simulated_label >= 1 else "within range"]
        for k in PARAMS])

    stat_rows = []
    for k in PARAMS:
        vals = [getattr(r, k) for r in rows if getattr(r, k) is not None]
        if vals:
            stat_rows.append([k.upper() if k != "spo2" else "SpO2", round(min(vals), 1), round(max(vals), 1),
                              round(sum(vals) / len(vals), 1), len(vals)])
    alerts = db.query(Alert).filter(Alert.patient_id == patient.id).order_by(Alert.created_at.desc()).limit(10).all()
    risks = db.query(RiskAssessment).filter(RiskAssessment.patient_id == patient.id).order_by(RiskAssessment.assessed_at.desc()).limit(8).all()
    default_sources = sorted({r.source for r in rows})

    sections = [
        _sec("Patient summary", [
            f"Patient: {_patient_row(patient, user)} | Age {patient.age} | Monitoring: {patient.monitoring_frequency} ({patient.readings_per_day}/day)",
            f"Conditions: {', '.join(patient.conditions or []) or 'None recorded'}",
            f"Period: last {days} days | Observations recorded: {len(rows)} of ~{expected} expected ({comp * 100:.0f}% adherence)",
            f"Delayed observations (>20 min): {delayed} | Data sources in period: {', '.join(default_sources) or 'none'}",
            f"Latest observation: " + (f"{latest.recorded_at.isoformat()}Z (source {latest.source}, simulated={latest.is_simulated})" if latest else "none recorded") +
            f" | Current status: {patient.monitoring_status}",
        ]),
        _sec("Latest observation vs baseline (score " + (str(latest.simulated_label) if latest and latest.simulated_label is not None else "n/a") + " = simulated label: 0 normal / 1 review / 2 urgent)", table=latest_tbl if latest else None),
        _sec("Vital-sign descriptive statistics (period)", table=_tbl(["Parameter", "Min", "Max", "Mean", "N"], stat_rows) if stat_rows else None),
        _sec("Recent alerts", table=_tbl(["Created", "Level", "Status", "Title"], [
            [a.created_at.strftime("%Y-%m-%d %H:%M"), a.level, a.status, a.title] for a in alerts]) if alerts else None),
        _sec("Recent risk-model assessments", table=_tbl(["Assessed", "Risk level", "Risk score", "Trend", "Source"], [
            [r.assessed_at.strftime("%Y-%m-%d %H:%M"), r.risk_level, round(r.risk_score or 0, 3), r.trend_direction, r.data_source] for r in risks]) if risks else None),
    ]
    sections = [s for s in sections if s is not None]
    meta = _meta(db, report_id, user, data_completeness=f"Monitoring adherence {comp * 100:.0f}% ({len(rows)}/{expected} observations)")
    return {"title": f"Patient monitoring report - {patient.code}", "meta": meta, "sections": sections,
            "primary_table": latest_tbl}


def build_patient_risk_history(db: Session, user: User, patient: Patient, params: dict, report_id: str):
    assessments = db.query(RiskAssessment).filter(RiskAssessment.patient_id == patient.id) \
        .order_by(RiskAssessment.assessed_at.desc()).limit(int(params.get("limit", 25))).all()
    rows = [[r.assessed_at.strftime("%Y-%m-%d %H:%M"), r.risk_level, round(r.risk_score or 0, 3),
             round(r.class_probabilities.get("urgent", 0), 3) if r.class_probabilities else None,
             "yes" if r.is_anomaly else "no", r.trend_direction,
             ", ".join((r.missingness or {}).get("flags", [])) or "-", r.data_source] for r in assessments]
    tbl = _tbl(["Assessed", "Risk level", "Risk score", "P(urgent)", "Anomaly", "Trend", "Monitoring flags", "Source"], rows)
    latest = assessments[0] if assessments else None
    factors = []
    for f in (latest.top_factors or []) if latest else []:
        factors.append([f.get("label"), f.get("value"), f.get("contribution"), f.get("direction")])
    sections = [
        _sec("Patient", [f"{_patient_row(patient, user)} | Conditions: {', '.join(patient.conditions or []) or 'none'}",
                         "Rule-flag reference: 0 = normal monitoring, 1 = needs clinical review, 2 = urgent escalation review (operational rules, not diagnoses)."]),
        _sec("Risk assessment history", table=tbl if rows else None),
        _sec("Top contributing factors of the latest assessment (SHAP where available)", table=_tbl(["Factor", "Value", "Contribution", "Direction"], factors) if factors else None),
    ]
    meta = _meta(db, report_id, user, data_completeness=f"{len(assessments)} stored assessments")
    return {"title": f"Patient risk history - {patient.code}", "meta": meta, "sections": sections, "primary_table": tbl}


def build_careproof_assessment(db: Session, user: User, patient: Patient, params: dict, report_id: str):
    q = db.query(CareProofAssessment).filter(CareProofAssessment.patient_id == patient.id)
    if params.get("assessment_id"):
        q = q.filter(CareProofAssessment.id == int(params["assessment_id"]))
    a = q.order_by(CareProofAssessment.assessed_at.desc()).first()
    if a is None:
        raise ValueError("No CareProof assessment found for this patient. Run an assessment first.")
    pillars = _tbl(["Pillar", "Score", "Max", "Achieved %", "Applicable indicators", "Missing evidence"], [
        [p["name"], p["score"] if p.get("included") else "N/A", p.get("max", p.get("weight")),
         f"{(p.get('pct') or 0) * 100:.0f}%" if p.get("included") else "not applicable",
         f"{p['applicable_indicators']}/{p['total_indicators']}", p.get("missing_evidence", 0)] for p in a.pillar_scores])
    ind = _tbl(["Code", "Indicator", "Weight", "Observed", "Required", "Score", "Evidence", "Orientation", "Critical"], [
        [r["code"], r["name"], r["weight"],
         "-" if r["observed"] is None else round(r["observed"], 3), r["required"],
         round(r["score"], 2), r["evidence_status"], r["orientation"], "YES" if r["critical"] else ""]
        for r in a.indicator_scores])
    crit = _tbl(["Code", "Indicator", "Score", "Max", "Evidence", "Finding"], [
        [c["code"], c["name"], c["score"], c["max_weight"], c["evidence_status"], c["note"][:160]] for c in a.critical_failures])
    recs = _tbl(["Priority", "Indicator", "Recommendation"], [
        [r["code"], r["indicator"], r["recommendation"]] for r in (a.recommendations or [])[:15]])
    sections = [
        _sec("Assessment summary", [
            f"Patient: {_patient_row(patient, user)} | Period: {a.period_start} to {a.period_end}",
            f"CareProof score: {a.total_score:.2f} / 100 | Gate status: {a.gate_status.upper()} | Evidence completeness: {a.evidence_completeness * 100:.0f}%",
            f"Provisional interpretation: {a.score_band}",
            "Critical safety gate: a critical indicator below 50% of its weight blocks the provisional band regardless of the average score.",
            "Scoring: positive indicator = min(observed/required,1) x weight; negative = max(0,1-observed/required) x weight; missing evidence = 0; N/A excluded with pillar weight redistributed.",
        ]),
        _sec("Pillar scores", table=pillars),
        _sec("Critical safety failures", paragraphs=["No critical safety gate failures."] if not a.critical_failures else None, table=crit if a.critical_failures else None),
        _sec("Indicator-level scores", table=ind),
        _sec("Improvement recommendations", table=recs if a.recommendations else None),
        _sec("Evidence sources", [f"{r['code']}: {r['sources'] or 'n/a'} - {r['note']}" for r in a.indicator_scores if r.get("sources")][:20]),
    ]
    meta = _meta(db, report_id, user, data_completeness=f"Evidence completeness {a.evidence_completeness * 100:.0f}% of applicable indicator weight")
    return {"title": f"CareProof assessment report - {patient.code}", "meta": meta, "sections": sections, "primary_table": ind}


def build_equipment_safety(db: Session, user: User, params: dict, report_id: str):
    items = db.query(Equipment).order_by(Equipment.code).all()
    patients = {p.id: p.code for p in db.query(Patient).all()}
    tbl = _tbl(["Code", "Equipment", "Category", "Patient", "Status", "Condition", "Calibration due", "Next maintenance", "Last inspection"], [
        [e.code, e.name, e.category, patients.get(e.patient_id, "unassigned"), e.status, e.condition,
         e.calibration_due, e.next_maintenance, e.last_inspection] for e in items])
    counts = {}
    for e in items:
        counts[e.status] = counts.get(e.status, 0) + 1
    flagged = [e for e in items if e.status != "operational"]
    flag_tbl = _tbl(["Code", "Equipment", "Patient", "Issue", "Action required"], [
        [e.code, e.name, patients.get(e.patient_id, "unassigned"), e.status,
         {"calibration_expired": "Do not rely on device readings; calibrate before use.",
          "maintenance_due": "Schedule preventive maintenance.",
          "under_repair": "Device quarantined - do not use until repair verified."}.get(e.status, "Review status")] for e in flagged])
    recent = db.query(EquipmentService).order_by(EquipmentService.performed_at.desc()).limit(20).all()
    eq_codes = {e.id: e.code for e in items}
    svc = _tbl(["Date", "Device", "Service", "Outcome", "Verified", "Performed by"], [
        [s.performed_at.strftime("%Y-%m-%d"), eq_codes.get(s.equipment_id), s.service_type, s.outcome,
         "yes" if s.verified else "no", s.performed_by] for s in recent])
    total = len(items) or 1
    operational = counts.get("operational", 0)
    sections = [
        _sec("Summary", [f"Devices registered: {len(items)} | Operational: {operational} ({operational / total * 100:.0f}%) | Flagged: {len(flagged)}",
                         "Connectivity is never treated as proof of calibration or measurement accuracy; only verified service records count.",
                         "Status counts: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))]),
        _sec("Devices flagged for action", table=flag_tbl if flagged else None),
        _sec("Equipment register", table=tbl),
        _sec("Recent service history", table=svc if recent else None),
    ]
    meta = _meta(db, report_id, user, data_completeness=f"{len(items)} equipment records; {sum(1 for s in recent if s.verified)} verified recent services",
                 limitations=COMMON_LIMITATIONS + ["Device status reflects records in this system; physical verification is required."])
    return {"title": "Equipment safety report", "meta": meta, "sections": sections, "primary_table": tbl}


def build_caregiver_competency(db: Session, user: User, params: dict, report_id: str):
    caregivers = db.query(Caregiver).order_by(Caregiver.code).all()
    comps = [caregiver_competency(db, c) for c in caregivers]
    tbl = _tbl(["Code", "Name", "Role", "Status", "Competency score", "Validated practical (of 9)", "Training current (of 9)", "Theory avg", "Qualifications verified"], [
        [c["code"], c["name"], c["role"], c["status"], c["competency_score"], c["validated_practical_categories"],
         c["training_current_categories"], c["theory_avg"], c["qualifications_verified"]] for c in comps])
    low = sorted(comps, key=lambda c: c["competency_score"])[:5]
    gap_rows = []
    for c in low:
        for g in c["gaps"][:4]:
            gap_rows.append([c["code"], g["label"], g["type"], g["recommendation"]])
    avg = round(sum(c["competency_score"] for c in comps) / max(1, len(comps)), 1)
    sections = [
        _sec("Summary", [f"Caregivers: {len(comps)} | Mean competency score: {avg}/100",
                         "Competency = mean over 9 categories of (40% theory + 60% validated practical). Theory quiz scores alone do not count as demonstrated practical competence. Only validated practical assessments by a qualified assessor are credited."]),
        _sec("Caregiver competency overview", table=tbl),
        _sec("Priority competency gaps (lowest-scoring caregivers)", table=_tbl(["Caregiver", "Category", "Gap", "Recommended action"], gap_rows) if gap_rows else None),
    ]
    meta = _meta(db, report_id, user, data_completeness="All caregiver assessment records in the register")
    return {"title": "Caregiver competency report", "meta": meta, "sections": sections, "primary_table": tbl}


def build_incident_investigation(db: Session, user: User, params: dict, report_id: str):
    patients = {p.id: p.code for p in db.query(Patient).all()}
    if params.get("incident_id"):
        inc = db.query(Incident).filter(Incident.id == int(params["incident_id"])).first()
        if not inc:
            raise ValueError("Incident not found")
        incidents = [inc]
    else:
        incidents = db.query(Incident).order_by(Incident.occurred_at.desc()).limit(15).all()
    tbl = _tbl(["Code", "Patient", "Category", "Severity", "Occurred", "Status", "Reported by"], [
        [i.code, patients.get(i.patient_id, "-"), i.category, i.severity,
         i.occurred_at.strftime("%Y-%m-%d %H:%M"), i.escalation_status, i.reported_by] for i in incidents])
    detail = []
    for i in incidents[:6]:
        detail.append(f"{i.code} [{i.severity}] {i.category}: {i.description} | Action: {i.action_taken or '-'} | "
                      f"Root cause: {i.root_cause or 'not established'} | Preventive action: {i.preventive_action or '-'} | "
                      f"Closed by: {i.closed_by or 'open'}")
    sections = [
        _sec("Incidents covered", table=tbl),
        _sec("Investigation detail", detail),
        _sec("Note", ["ML models never close clinical incidents. Closure requires a named human reviewer with root-cause and preventive-action fields."]),
    ]
    meta = _meta(db, report_id, user, data_completeness=f"{len(incidents)} incident records")
    return {"title": "Incident investigation report", "meta": meta, "sections": sections, "primary_table": tbl}


def build_monthly_quality(db: Session, user: User, params: dict, report_id: str):
    since = utcnow() - timedelta(days=30)
    patients = db.query(Patient).count()
    active = db.query(Patient).filter(Patient.monitoring_status == "monitored").count()
    latest_ids = db.query(func.max(CareProofAssessment.id)).group_by(CareProofAssessment.patient_id).all()
    latest_ids = [x[0] for x in latest_ids]
    assessments = db.query(CareProofAssessment).filter(CareProofAssessment.id.in_(latest_ids)).all() if latest_ids else []
    avg_score = round(sum(a.total_score for a in assessments) / len(assessments), 1) if assessments else 0
    blocked = sum(1 for a in assessments if a.gate_status == "blocked")
    bands = {}
    for a in assessments:
        k = "Blocked" if a.gate_status == "blocked" else ("Band A (>=85)" if a.total_score >= 85 else "Band B (70-84)" if a.total_score >= 70 else "Band C (50-69)" if a.total_score >= 50 else "Band D (<50)")
        bands[k] = bands.get(k, 0) + 1
    pillar_avg = {}
    for a in assessments:
        for p in a.pillar_scores:
            if p.get("included"):
                pillar_avg.setdefault(p["code"], []).append((p["score"] / p["max"]) * 100)
    pillar_tbl = _tbl(["Pillar", "Mean achieved %"], [[k, round(sum(v) / len(v), 1)] for k, v in pillar_avg.items()])
    band_tbl = _tbl(["Provisional band", "Patients"], [[k, v] for k, v in sorted(bands.items())])
    eq_counts = dict(db.query(Equipment.status, func.count(Equipment.id)).group_by(Equipment.status).all())
    inc_counts = dict(db.query(Incident.category, func.count(Incident.id)).group_by(Incident.category).all())
    alerts = db.query(Alert).filter(Alert.created_at >= since).all()
    acked = sum(1 for a in alerts if a.acknowledged_at and (a.acknowledged_at - a.created_at).total_seconds() <= 4 * 3600)
    out_rows = db.query(func.avg(OutcomeRecord.satisfaction), func.sum(OutcomeRecord.unplanned_transfers),
                        func.sum(OutcomeRecord.adverse_events), func.avg(OutcomeRecord.care_plan_adherence_pct)).first()
    sections = [
        _sec("Quality summary (last 30 days)", [
            f"Patients registered: {patients} | Currently monitored: {active}",
            f"Mean CareProof score: {avg_score}/100 across {len(assessments)} patients | Critical-gate blocked: {blocked}",
            f"Alerts in period: {len(alerts)} | Acknowledged within 4h: {acked} ({(acked / len(alerts) * 100) if alerts else 0:.0f}%)",
            f"Mean satisfaction: {round(out_rows[0] or 0, 1)}/10 | Unplanned transfers: {out_rows[1] or 0} | Adverse events: {out_rows[2] or 0} | Mean care-plan adherence: {round(out_rows[3] or 0, 1)}%",
            "Equipment status: " + ", ".join(f"{k}={v}" for k, v in eq_counts.items()),
            "Incidents by category: " + ", ".join(f"{k}={v}" for k, v in inc_counts.items()),
        ]),
        _sec("CareProof pillar performance (mean achieved %)", table=pillar_tbl if pillar_avg else None),
        _sec("Provisional score bands", table=band_tbl if bands else None),
        _sec("Interpretation", [a.score_band for a in assessments[:1]] + ["No certification is implied by any score band."]),
    ]
    meta = _meta(db, report_id, user, data_completeness=f"{len(assessments)} latest patient assessments included")
    return {"title": "Monthly quality report", "meta": meta, "sections": sections, "primary_table": pillar_tbl if pillar_avg else None}


def build_research_pilot(db: Session, user: User, params: dict, report_id: str):
    stats_row = db.query(SystemSetting).filter(SystemSetting.key == "seed_stats").first()
    seed_stats = stats_row.value if stats_row else {}
    meta_path = None
    try:
        from ..config import MODELS_DIR
        meta_path = json.loads((MODELS_DIR / "metadata.json").read_text())
    except Exception:
        meta_path = {}
    ids = [x[0] for x in db.query(func.max(CareProofAssessment.id)).group_by(CareProofAssessment.patient_id).all()]
    assessments = db.query(CareProofAssessment).filter(CareProofAssessment.id.in_(ids)).all() if ids else []
    patients = {p.id: p for p in db.query(Patient).all()}
    scores = [a.total_score for a in assessments]
    avg = round(sum(scores) / len(scores), 1) if scores else 0
    # tier comparison (synthetic latent variable) + associations
    tier_groups = {}
    for a in assessments:
        t = patients[a.patient_id].tier if a.patient_id in patients else "unknown"
        tier_groups.setdefault(t, []).append(a.total_score)
    tier_tbl = _tbl(["Cohort tier", "N", "Mean CareProof score", "Min", "Max"], [
        [t, len(v), round(sum(v) / len(v), 1), min(v), max(v)] for t, v in sorted(tier_groups.items())])
    # association: score vs satisfaction; score vs adherence
    pairs_sat, pairs_adh = [], []
    for a in assessments:
        p = patients.get(a.patient_id)
        if not p:
            continue
        o = db.query(OutcomeRecord).filter(OutcomeRecord.patient_id == p.id).order_by(OutcomeRecord.recorded_at.desc()).first()
        if o:
            pairs_sat.append((a.total_score, o.satisfaction or 0))
            pairs_adh.append((a.total_score, o.care_plan_adherence_pct or 0))

    def pearson(pairs):
        if len(pairs) < 3:
            return None
        xs = [x for x, _ in pairs]; ys = [y for _, y in pairs]
        mx = sum(xs) / len(xs); my = sum(ys) / len(ys)
        num = sum((x - mx) * (y - my) for x, y in pairs)
        den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
        return round(num / den, 3) if den else None

    m = meta_path.get("models", {}) if meta_path else {}
    rf = m.get("risk_random_forest", {}); lr = m.get("risk_logistic_regression", {}); iso = m.get("anomaly_isolation_forest", {})
    ml_tbl = _tbl(["Model", "Task", "Key metric", "Value"], [
        ["RandomForest", "Risk classification", "Macro F1 (held-out patients)", rf.get("macro_f1")],
        ["RandomForest", "Risk classification", "Accuracy", rf.get("accuracy")],
        ["LogisticRegression (baseline)", "Risk classification", "Macro F1", lr.get("macro_f1")],
        ["IsolationForest", "Anomaly detection", "Recall", iso.get("recall")],
        ["IsolationForest", "Anomaly detection", "Precision", iso.get("precision")],
        ["Trend rules", "Gradual deterioration windows", "F1", (meta_path.get("trend_model") or {}).get("f1")],
        ["Missingness rules", "Injected monitoring gaps", "F1", ((meta_path.get("missingness_model") or {}).get("gap_detection") or {}).get("f1")],
    ])
    eq_total = db.query(Equipment).count()
    eq_ok = db.query(Equipment).filter(Equipment.status == "operational").count()
    comps = [caregiver_competency(db, c) for c in db.query(Caregiver).all()]
    comp_avg = round(sum(c["competency_score"] for c in comps) / max(1, len(comps)), 1)
    sections = [
        _sec("Dataset overview", [
            f"Monitoring dataset: patients={seed_stats.get('patients')}, vital readings={seed_stats.get('vital_readings')}, caregivers={seed_stats.get('caregivers')}, equipment={seed_stats.get('equipment')}, incidents={seed_stats.get('incidents')}",
            "Cohort mix (latent tier): " + ", ".join(f"{t}={len(v)}" for t, v in sorted(tier_groups.items())),
            "Pilot analytics computed on the platform monitoring dataset; not clinical research findings."]),
        _sec("Pilot quality indicators", [
            f"Mean CareProof score: {avg}/100 across {len(assessments)} patients | Critical gate blocked: {sum(1 for a in assessments if a.gate_status == 'blocked')}",
            f"Equipment operational: {eq_ok}/{eq_total} ({(eq_ok / eq_total * 100) if eq_total else 0:.0f}%) | Mean caregiver competency: {comp_avg}/100",
        ]),
        _sec("Score by cohort tier (validates spread, not clinical performance)", table=tier_tbl),
        _sec("Model evaluation on the monitoring dataset (patient-level held-out split)", table=ml_tbl),
        _sec("Associations (descriptive only - NOT causation)", [
            f"Pearson r, CareProof score vs satisfaction: {pearson(pairs_sat)} (n={len(pairs_sat)})",
            f"Pearson r, CareProof score vs care-plan adherence: {pearson(pairs_adh)} (n={len(pairs_adh)})",
            "These associations reflect the dataset design (latent cohort tier) and must not be interpreted as evidence that higher scores cause better outcomes."]),
        _sec("References", _references(db, ["quality_standards", "home_healthcare", "patient_safety"], 5)),
    ]
    meta = _meta(db, report_id, user,
                 data_completeness=f"{len(assessments)} assessments; platform monitoring dataset",
                 limitations=COMMON_LIMITATIONS + [
                     "Pilot analysis is computed on the platform monitoring dataset; it demonstrates the analysis pipeline only.",
                     "No ethics approval, consent or real-world sample is represented."])
    return {"title": "Research pilot analysis", "meta": meta, "sections": sections, "primary_table": tier_tbl}


# ---------------------------------------------------------------- renderers
def _render_pdf(report: dict, path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak

    NAVY = colors.HexColor("#0b2545"); TEAL = colors.HexColor("#0d9488"); GREY = colors.HexColor("#e2e8f0")
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=18, textColor=NAVY, alignment=0, spaceAfter=2)
    sub = ParagraphStyle("sub", parent=styles["Normal"], fontSize=9, textColor=TEAL, spaceAfter=8)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12, textColor=NAVY, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("body", parent=styles["Normal"], fontSize=8.6, leading=11.4, textColor=colors.HexColor("#1f2937"))
    small = ParagraphStyle("small", parent=styles["Normal"], fontSize=7.6, leading=9.8, textColor=colors.HexColor("#374151"))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(15 * mm, 10 * mm, f"CareProof AI | {report['meta']['report_id']} | {DATASET_NOTICE[:60]}...")
        canvas.drawRightString(195 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=14 * mm, bottomMargin=16 * mm, title=report["title"], author="CareProof AI")
    story = [Paragraph(escape(report["title"]), h1),
             Paragraph(escape("CareProof AI - Measure Care. Prove Trust. | Decision-support prototype - NOT FOR CLINICAL USE"), sub)]
    # meta block
    meta_rows = []
    for k, v in report["meta"].items():
        if k == "limitations":
            continue
        meta_rows.append([Paragraph(f"<b>{escape(k.replace('_', ' ').title())}</b>", small), Paragraph(escape(str(v)), small)])
    mtab = Table(meta_rows, colWidths=[38 * mm, 142 * mm])
    mtab.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                              ("BOX", (0, 0), (-1, -1), 0.5, GREY), ("INNERGRID", (0, 0), (-1, -1), 0.25, GREY),
                              ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story.append(mtab)

    for si, sec in enumerate(report["sections"]):
        story.append(Paragraph(escape(sec["heading"]), h2))
        for ptxt in sec.get("paragraphs", []):
            if ptxt:
                story.append(Paragraph(escape(str(ptxt)), body))
                story.append(Spacer(1, 2))
        tb = sec.get("table")
        if tb and tb.get("rows"):
            cols = tb["columns"]
            data = [[Paragraph(f"<b>{escape(str(c))}</b>", small) for c in cols]]
            for r in tb["rows"][:120]:
                data.append([Paragraph(escape(str(x)), small) for x in r])
            n = len(cols)
            widths = [180 * mm / n] * n
            if n == 2:
                widths = [55 * mm, 125 * mm]
            t = Table(data, colWidths=widths, repeatRows=1)
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                                   ("GRID", (0, 0), (-1, -1), 0.3, GREY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                                   ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]))
            story.append(t)
            if len(tb["rows"]) > 120:
                story.append(Paragraph(f"... {len(tb['rows']) - 120} more rows omitted (export CSV for the full data).", small))
        story.append(Spacer(1, 4))

    story.append(Paragraph("Limitations", h2))
    for lim in report["meta"].get("limitations", []):
        story.append(Paragraph("• " + escape(lim), body))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def _render_csv(report: dict, path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["# CareProof AI report", report["title"]])
        for k, v in report["meta"].items():
            w.writerow([f"# {k}", "; ".join(v) if isinstance(v, list) else v])
        for sec in report["sections"]:
            w.writerow([])
            w.writerow([f"## {sec['heading']}"])
            for ptxt in sec.get("paragraphs", []):
                w.writerow([ptxt])
            tb = sec.get("table")
            if tb and tb.get("rows"):
                w.writerow(tb["columns"])
                for r in tb["rows"]:
                    w.writerow(r)


def generate_report(db: Session, user: User, report_type: str, fmt: str, patient_id: Optional[int],
                    params: dict) -> ReportRecord:
    if report_type not in REPORT_TYPES:
        raise ValueError(f"Unknown report type. Valid: {', '.join(REPORT_TYPES)}")
    if fmt not in ("pdf", "csv"):
        raise ValueError("format must be pdf or csv")
    stamp = utcnow()
    report_id = f"RPT-{stamp.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    patient = None
    if patient_id is not None:
        patient = db.query(Patient).filter(Patient.id == patient_id).first()
        if not patient:
            raise ValueError("Patient not found")

    builders_with_patient = {"patient_monitoring", "patient_risk_history", "careproof_assessment"}
    if report_type in builders_with_patient:
        if patient is None:
            raise ValueError("patient_id is required for this report type")
        if report_type == "patient_monitoring":
            report = build_patient_monitoring(db, user, patient, params, report_id)
        elif report_type == "patient_risk_history":
            report = build_patient_risk_history(db, user, patient, params, report_id)
        else:
            report = build_careproof_assessment(db, user, patient, params, report_id)
    elif report_type == "equipment_safety":
        report = build_equipment_safety(db, user, params, report_id)
    elif report_type == "caregiver_competency":
        report = build_caregiver_competency(db, user, params, report_id)
    elif report_type == "incident_investigation":
        report = build_incident_investigation(db, user, params, report_id)
    elif report_type == "monthly_quality":
        report = build_monthly_quality(db, user, params, report_id)
    else:
        report = build_research_pilot(db, user, params, report_id)

    report["meta"]["methodology"] = METHODOLOGY[report_type]
    if report_type in ("research_pilot_analysis", "equipment_safety", "caregiver_competency", "monthly_quality"):
        cats = ["quality_standards", "patient_safety", "home_healthcare", "equipment_safety", "caregiver_competency"]
        report["meta"]["source_references"] = "; ".join(_references(db, cats, 4)) or "Evidence library empty"

    ext = "pdf" if fmt == "pdf" else "csv"
    filename = f"{report_id}.{ext}"
    path = REPORTS_DIR / filename
    if fmt == "pdf":
        _render_pdf(report, path)
    else:
        _render_csv(report, path)

    rec = ReportRecord(report_id=report_id, report_type=report_type, format=fmt, title=report["title"],
                       patient_id=patient_id, file_path=str(path), generated_at=stamp,
                       generated_by=f"{user.name} ({user.email})", dataset_type=report["meta"]["dataset_type"],
                       params=params, size_bytes=path.stat().st_size)
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec
