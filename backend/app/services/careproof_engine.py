"""CareProof Standard v1.0 (PROPOSED framework) - 100-point weighted quality assessment engine.

Five pillars (default equal weights, configurable):
  Patient Safety, Equipment Reliability, Caregiver Competency, Clinical Monitoring,
  Patient Outcomes & Experience.

Scoring:
  positive indicator: ratio = clamp(observed / required, 0, 1); score = ratio * indicator weight
  negative indicator: ratio = clamp(1 - observed / required, 0, 1); score = ratio * indicator weight
  missing evidence   : 0 points (never full points for missing/unverified data)
  not applicable     : indicator excluded and pillar weight redistributed across applicable indicators
  critical gate      : any critical indicator below 50% of its weight blocks the provisional band.

This is a proposed framework awaiting independent validation. It is NOT a certification.
"""
from datetime import timedelta, date, datetime
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from ..config import METHODOLOGY_VERSION
from ..models import (Patient, CareProcessRecord, Equipment, EquipmentService, Caregiver, CaregiverTraining,
                      CaregiverAssessment, VitalReading, Alert, Incident, OutcomeRecord, CareProofPillar,
                      CareProofIndicator, CareProofAssessment)
from ..security import utcnow

CRITICAL_GATE_FRACTION = 0.5
COMPETENCY_CATEGORIES = ["basic_patient_care", "infection_prevention", "vital_signs", "medication_safety",
                         "emergency_response", "equipment_operation", "patient_communication",
                         "clinical_documentation", "privacy_confidentiality"]

RECOMMENDATIONS = {
    "SAF-01": "Strengthen infection prevention compliance on home visits (re-training + visit audits).",
    "SAF-02": "Close medication administration documentation gaps; require signed MAR entries.",
    "SAF-03": "Enforce two-identifier patient verification on every visit and document it.",
    "SAF-04": "Complete emergency kit checks and emergency-preparedness drills for every assigned caregiver.",
    "EQP-01": "Complete equipment registration records (serial, model, purchase and calibration dates).",
    "EQP-02": "Resolve expired or missing calibration before the device is used for patient measurements.",
    "EQP-03": "Schedule overdue preventive maintenance and record the service outcome.",
    "EQP-04": "Complete functional inspection and resolve open equipment faults.",
    "CRG-01": "Verify caregiver qualifications with the issuing institution before independent practice.",
    "CRG-02": "Close expired or missing mandatory training (infection control, medication safety, emergency response).",
    "CRG-03": "Arrange validated practical skill assessments by a qualified assessor.",
    "CRG-04": "Schedule knowledge assessment refreshers for caregivers below the required score.",
    "MON-01": "Improve vital-sign monitoring adherence to the care-plan cadence.",
    "MON-02": "Complete all required observations per reading (incomplete observation sets).",
    "MON-03": "Reduce delayed data transmission; readings must reach the record within the delay tolerance.",
    "MON-04": "Ensure every abnormal reading alert is acknowledged and escalated within the response window.",
    "OUT-01": "Address patient satisfaction gaps through structured follow-up and care-plan review.",
    "OUT-02": "Investigate adverse events with root-cause analysis and preventive actions.",
    "OUT-03": "Review care plans for patients with unplanned hospital transfers.",
    "OUT-04": "Improve care-plan adherence and documentation continuity.",
}

PROPOSED_BANDS = [
    (85, "Provisional Band A - meets the proposed threshold (NOT a certification)"),
    (70, "Provisional Band B - partially meets the proposed threshold (NOT a certification)"),
    (50, "Provisional Band C - below the proposed threshold"),
    (0, "Provisional Band D - well below the proposed threshold"),
]


class EvidenceCtx:
    def __init__(self, db: Session, patient: Patient, start: datetime, end: datetime):
        self.db = db
        self.patient = patient
        self.start = start
        self.end = end
        self.end_date = end.date()
        self.records = db.query(CareProcessRecord).filter(
            CareProcessRecord.patient_id == patient.id,
            CareProcessRecord.recorded_at >= start, CareProcessRecord.recorded_at <= end).all()
        self.equipment = db.query(Equipment).filter(
            Equipment.patient_id == patient.id, Equipment.status != "retired").all()
        self.caregiver = db.query(Caregiver).filter(Caregiver.id == patient.assigned_caregiver_id).first() \
            if patient.assigned_caregiver_id else None
        self.readings = db.query(VitalReading).filter(
            VitalReading.patient_id == patient.id, VitalReading.recorded_at >= start,
            VitalReading.recorded_at <= end).order_by(VitalReading.recorded_at).all()
        self.alerts = db.query(Alert).filter(
            Alert.patient_id == patient.id, Alert.created_at >= start, Alert.created_at <= end).all()
        self.outcome = db.query(OutcomeRecord).filter(OutcomeRecord.patient_id == patient.id) \
            .order_by(OutcomeRecord.recorded_at.desc()).first()
        self.incidents = db.query(Incident).filter(
            Incident.patient_id == patient.id, Incident.occurred_at >= start, Incident.occurred_at <= end).all()


def _ev(applicable=True, observed=0.0, evidence_status="verified", sources="", note=""):
    return {"applicable": applicable, "observed": float(observed), "evidence_status": evidence_status,
            "sources": sources, "note": note}


def _ratio(num, den):
    return (num / den) if den else 0.0


def collect_evidence(code: str, ctx: EvidenceCtx) -> Dict[str, Any]:
    p = ctx.patient
    # ---------- Pillar 1: Patient Safety ----------
    if code == "SAF-01":
        if not ctx.records:
            return _ev(True, 0.0, "missing", "care process records", "No visit/care process records in the period")
        n = len(ctx.records); ok = sum(1 for r in ctx.records if r.infection_prevention_followed)
        inf = sum(1 for i in ctx.incidents if i.category == "infection_control_failure")
        return _ev(True, _ratio(ok, n), "verified", f"{n} care process records; {inf} infection-control incidents",
                   f"{ok}/{n} records show infection prevention compliance" + (f"; {inf} infection-control incident(s) recorded" if inf else ""))
    if code == "SAF-02":
        vals = [r for r in ctx.records if r.med_admin_documented is not None]
        if not vals:
            return _ev(False, 0.0, "verified", "care process records", "No medication administration expected/recorded for this patient (not applicable)")
        ok = sum(1 for r in vals if r.med_admin_documented)
        med_err = sum(1 for i in ctx.incidents if i.category == "medication_error")
        return _ev(True, _ratio(ok, len(vals)), "verified", f"{len(vals)} medication documentation entries; {med_err} medication-error incidents",
                   f"{ok}/{len(vals)} medication administrations documented")
    if code == "SAF-03":
        if not ctx.records:
            return _ev(True, 0.0, "missing", "care process records", "No records to verify patient identification")
        ok = sum(1 for r in ctx.records if r.patient_id_verified)
        return _ev(True, _ratio(ok, len(ctx.records)), "verified", f"{len(ctx.records)} care process records",
                   f"{ok}/{len(ctx.records)} visits verified the patient's identity")
    if code == "SAF-04":
        if not ctx.records:
            return _ev(True, 0.0, "missing", "care process records", "No emergency-preparedness checks recorded")
        ok = sum(1 for r in ctx.records if r.emergency_kit_checked and (r.safety_checklist_pct or 0) >= 80)
        return _ev(True, _ratio(ok, len(ctx.records)), "verified", f"{len(ctx.records)} care process records",
                   f"{ok}/{len(ctx.records)} visits completed emergency-kit check and safety checklist >=80%")

    # ---------- Pillar 2: Equipment Reliability ----------
    eq = ctx.equipment
    if code in ("EQP-01", "EQP-02", "EQP-03", "EQP-04"):
        if not eq:
            required_cats = p.required_equipment or []
            if code in ("EQP-01",) and required_cats:
                return _ev(True, 0.0, "missing", "equipment register",
                           f"Care plan requires equipment ({', '.join(required_cats)}) but none is registered to this patient")
            return _ev(False, 0.0, "verified", "equipment register", "No equipment assigned / required [not applicable]")
    if code == "EQP-01":
        complete = 0
        for e in eq:
            if e.serial_number and e.manufacturer and e.model and e.purchase_date and e.calibration_due and e.next_maintenance:
                complete += 1
        return _ev(True, _ratio(complete, len(eq)), "verified", f"{len(eq)} equipment records",
                   f"{complete}/{len(eq)} assigned devices have complete registration data")
    if code == "EQP-02":
        valid = 0
        for e in eq:
            cal_valid = e.calibration_due is not None and e.calibration_date is not None and e.calibration_due >= ctx.end_date \
                and (ctx.end_date - e.calibration_date).days <= 366
            svc = ctx.db.query(EquipmentService).filter_by(equipment_id=e.id, service_type="calibration",
                                                            outcome="passed", verified=True) \
                .filter(EquipmentService.performed_at <= ctx.end).all()
            if cal_valid and svc:
                valid += 1
        return _ev(True, _ratio(valid, len(eq)), "verified", f"{len(eq)} equipment records, verified calibration records",
                   f"{valid}/{len(eq)} devices have valid, verified calibration")
    if code == "EQP-03":
        ok = 0
        for e in eq:
            on_time = e.next_maintenance is not None and e.next_maintenance >= ctx.end_date
            has_pm = ctx.db.query(EquipmentService).filter_by(equipment_id=e.id, service_type="preventive_maintenance",
                                                              outcome="passed", verified=True) \
                .filter(EquipmentService.performed_at <= ctx.end, EquipmentService.performed_at >= ctx.end - timedelta(days=365)).first() is not None
            if on_time and has_pm:
                ok += 1
        return _ev(True, _ratio(ok, len(eq)), "verified", f"{len(eq)} equipment records, service history",
                   f"{ok}/{len(eq)} devices have recorded preventive maintenance and a future due date")
    if code == "EQP-04":
        ok = 0
        for e in eq:
            inspected = e.last_inspection is not None and (ctx.end_date - e.last_inspection).days <= 90
            unresolved_fault = ctx.db.query(EquipmentService).filter_by(equipment_id=e.id, service_type="fault_report",
                                                                        outcome="open").first() is not None
            if inspected and e.status not in ("under_repair", "calibration_expired", "maintenance_due") and not unresolved_fault:
                ok += 1
        return _ev(True, _ratio(ok, len(eq)), "verified", f"{len(eq)} equipment records, fault reports",
                   f"{ok}/{len(eq)} devices are in operational status with a recent inspection and no open fault")

    # ---------- Pillar 3: Caregiver Competency ----------
    cg = ctx.caregiver
    if code in ("CRG-01", "CRG-02", "CRG-03", "CRG-04") and cg is None:
        return _ev(False, 0.0, "missing", "caregiver register", "No caregiver assigned to this patient [not applicable]")
    if code == "CRG-01":
        quals = cg.qualifications or []
        ok = sum(1 for q in quals if q.get("verified"))
        observed = 1.0 if ok >= 1 else 0.0
        return _ev(True, observed, "verified" if quals else "missing", f"caregiver {cg.code} qualification records",
                   f"{ok}/{len(quals)} recorded qualifications are verified" if quals else "No qualification records")
    if code == "CRG-02":
        trainings = ctx.db.query(CaregiverTraining).filter(CaregiverTraining.caregiver_id == cg.id).all()
        best = {}
        for t in trainings:
            if t.category not in best or (t.completed_at and best[t.category].completed_at and t.completed_at > best[t.category].completed_at):
                best[t.category] = t
        valid = sum(1 for c in COMPETENCY_CATEGORIES
                    if c in best and (best[c].expires_at is None or best[c].expires_at >= ctx.end_date))
        return _ev(True, _ratio(valid, len(COMPETENCY_CATEGORIES)), "verified" if trainings else "missing",
                   f"{len(trainings)} training records for caregiver {cg.code}",
                   f"{valid}/{len(COMPETENCY_CATEGORIES)} required training categories current (not expired)")
    if code in ("CRG-03", "CRG-04"):
        method = "practical_assessment" if code == "CRG-03" else "theory_quiz"
        assessments = ctx.db.query(CaregiverAssessment).filter(
            CaregiverAssessment.caregiver_id == cg.id, CaregiverAssessment.method == method).all()
        latest = {}
        for a in assessments:
            if a.category not in latest or a.assessed_at > latest[a.category].assessed_at:
                latest[a.category] = a
        good = 0; considered = 0
        for c in COMPETENCY_CATEGORIES:
            a = latest.get(c)
            if not a:
                continue
            considered += 1
            if a.expires_at is not None and a.expires_at < ctx.end_date:
                continue
            if code == "CRG-03":
                valid = bool(a.is_validated and a.assessor_qualification and a.score >= 70)
                good += 1 if valid else 0
            else:
                good += 1 if a.score >= 70 else 0
        if not assessments:
            return _ev(True, 0.0, "missing", "caregiver assessments", f"No {method.replace('_', ' ')} records")
        if code == "CRG-03":
            return _ev(True, _ratio(good, len(COMPETENCY_CATEGORIES)), "verified",
                       f"{len(assessments)} practical assessments for caregiver {cg.code}",
                       f"{good}/{len(COMPETENCY_CATEGORIES)} categories have a validated practical assessment by a qualified assessor (score >=70, not expired)")
        mean = (sum(min(100.0, latest[c].score) for c in latest) / len(latest)) / 100.0 if latest else 0.0
        return _ev(True, mean, "verified", f"{len(assessments)} knowledge quizzes for caregiver {cg.code}",
                   f"Mean latest knowledge score {mean * 100:.1f}% across {len(latest)} categories")

    # ---------- Pillar 4: Clinical Monitoring ----------
    if code.startswith("MON-") and not ctx.readings and p.monitoring_status != "monitored":
        return _ev(False, 0.0, "verified", "monitoring plan",
                   f"Monitoring plan is '{p.monitoring_status}' and no observations were recorded in the period [not applicable]")
    if code == "MON-01":
        days = max(1.0, (ctx.end - ctx.start).total_seconds() / 86400.0)
        expected = max(1.0, (p.readings_per_day or 4) * days)
        observed = min(1.0, len(ctx.readings) / expected)
        return _ev(True, observed, "verified", f"{len(ctx.readings)} observations vs {expected:.0f} expected from cadence {p.monitoring_frequency}",
                   f"Monitoring adherence {len(ctx.readings)}/{expected:.0f} expected observations")
    if code == "MON-02":
        if not ctx.readings:
            return _ev(True, 0.0, "missing", "vital-sign observations", "No observations in the period")
        required_params = ["hr", "spo2", "sbp", "dbp", "temp", "rr"]
        if (p.baseline_vitals or {}).get("glucose") is not None:
            required_params.append("glucose")
        complete = sum(1 for r in ctx.readings if all(getattr(r, k) is not None for k in required_params))
        return _ev(True, _ratio(complete, len(ctx.readings)), "verified", f"{len(ctx.readings)} observations",
                   f"{complete}/{len(ctx.readings)} observations contain every required parameter")
    if code == "MON-03":
        if not ctx.readings:
            return _ev(True, 0.0, "missing", "vital-sign observations", "No observations in the period")
        from ..config import DELAY_TOLERANCE_MINUTES
        ok = sum(1 for r in ctx.readings
                 if r.received_at and r.recorded_at and (r.received_at - r.recorded_at).total_seconds() / 60.0 <= DELAY_TOLERANCE_MINUTES)
        return _ev(True, _ratio(ok, len(ctx.readings)), "verified", f"{len(ctx.readings)} observations timestamps",
                   f"{ok}/{len(ctx.readings)} observations received within {DELAY_TOLERANCE_MINUTES} min of measurement")
    if code == "MON-04":
        # alerts younger than the 4h response window are not yet due and are excluded
        alerts = [a for a in ctx.alerts if a.level in ("review_required", "urgent_escalation")
                  and (ctx.end - a.created_at).total_seconds() >= 4 * 3600]
        if not alerts:
            return _ev(True, 1.0, "verified", "alert records",
                       "No review/urgent alerts older than the 4-hour response window in the period (verified absence)" if ctx.readings else "No observations or alerts in the period")
        responded = 0
        for a in alerts:
            ts = a.acknowledged_at or a.resolved_at
            if ts is not None and (ts - a.created_at).total_seconds() <= 4 * 3600:
                responded += 1
        return _ev(True, _ratio(responded, len(alerts)), "verified", f"{len(alerts)} abnormal-reading alerts",
                   f"{responded}/{len(alerts)} abnormal-reading alerts acknowledged/resolved within 4 hours")

    # ---------- Pillar 5: Outcomes & Experience ----------
    o = ctx.outcome
    if code == "OUT-01":
        if not o or o.satisfaction is None:
            return _ev(True, 0.0, "missing", "outcome records", "No patient satisfaction record in the period")
        return _ev(True, min(1.0, o.satisfaction / 10.0), "verified", f"outcome record {o.period_start} to {o.period_end}",
                   f"Patient satisfaction {o.satisfaction:g}/10")
    if code == "OUT-02":
        if not o:
            return _ev(True, 0.0, "missing", "outcome records", "No outcome record - adverse events unverified")
        return _ev(True, float(o.adverse_events or 0), "verified", "outcome record",
                   f"{o.adverse_events or 0} documented adverse event(s) in the period (inverse-scored)")
    if code == "OUT-03":
        if not o:
            return _ev(True, 0.0, "missing", "outcome records", "No outcome record - transfers unverified")
        return _ev(True, float(o.unplanned_transfers or 0), "verified", "outcome record",
                   f"{o.unplanned_transfers or 0} unplanned hospital transfer(s) in the period (inverse-scored)")
    if code == "OUT-04":
        if not o:
            return _ev(True, 0.0, "missing", "outcome records", "No outcome record - adherence unverified")
        adherence = min(1.0, float(o.care_plan_adherence_pct or 0) / 100.0)
        doc = _ratio(sum(1 for r in ctx.records if r.documentation_complete), len(ctx.records)) if ctx.records else None
        observed = adherence if doc is None else 0.6 * adherence + 0.4 * doc
        return _ev(True, observed, "verified" if ctx.records else "partial", "outcome record; care process records",
                   f"Care-plan adherence {adherence * 100:.0f}%" + (f"; documentation completeness {doc * 100:.0f}%" if doc is not None else ""))
    return _ev(False, 0.0, "missing", "", "Unknown indicator code")


def _band(total: float, blocked: bool, n_fail: int) -> str:
    if blocked:
        return f"Critical safety gate BLOCKED - {n_fail} critical indicator(s) below 50% of weight (NOT a certification)"
    for threshold, label in PROPOSED_BANDS:
        if total >= threshold:
            return label
    return PROPOSED_BANDS[-1][1]


def get_standard(db: Session) -> dict:
    pillars = db.query(CareProofPillar).order_by(CareProofPillar.sort_order).all()
    indicators = db.query(CareProofIndicator).filter(CareProofIndicator.active == True).order_by(CareProofIndicator.id).all()  # noqa: E712
    return {
        "pillars": [{"code": p.code, "name": p.name, "weight": p.weight, "description": p.description} for p in pillars],
        "indicators": [{"id": i.id, "pillar": i.pillar, "code": i.code, "name": i.name, "description": i.description,
                        "weight": i.weight, "orientation": i.orientation, "critical": i.critical,
                        "required_performance": i.required_performance, "unit": i.unit} for i in indicators],
        "methodology_version": METHODOLOGY_VERSION,
        "disclaimer": ("Proposed framework (v1.0) for quality improvement and research use. Not independently validated, not a "
                       "certification of hospital-grade care. Formula: indicator ratio x weight (inverse for negatively "
                       "oriented indicators). Missing evidence scores 0. Not-applicable indicators are excluded and "
                       "weights redistributed. Critical indicators below 50% block the provisional band."),
    }


def assess_patient(db: Session, patient: Patient, period_days: int = 30, end: Optional[datetime] = None,
                   created_by: Optional[str] = None, store: bool = True) -> dict:
    end = end or utcnow()
    start = end - timedelta(days=period_days)
    ctx = EvidenceCtx(db, patient, start, end)
    pillars = db.query(CareProofPillar).order_by(CareProofPillar.sort_order).all()
    indicators = db.query(CareProofIndicator).filter(CareProofIndicator.active == True).order_by(CareProofIndicator.id).all()  # noqa: E712
    if not pillars or not indicators:
        raise RuntimeError("CareProof standard is not configured")

    ind_rows: List[dict] = []
    for ind in indicators:
        ev = collect_evidence(ind.code, ctx)
        required = max(1e-9, float(ind.required_performance or 1.0))
        if not ev["applicable"]:
            ind_rows.append({
                "code": ind.code, "name": ind.name, "pillar": ind.pillar, "weight": ind.weight,
                "orientation": ind.orientation, "critical": bool(ind.critical), "applicable": False,
                "observed": None, "required": ind.required_performance, "ratio": None, "score": 0.0,
                "max_weight": ind.weight, "evidence_status": "not_applicable",
                "sources": ev["sources"], "note": ev.get("note", ""), "measured": None,
            })
            continue
        observed = float(ev["observed"])
        if ev["evidence_status"] == "missing":
            ratio = 0.0
        elif ind.orientation == "negative":
            ratio = max(0.0, min(1.0, 1.0 - observed / required))
        else:
            ratio = max(0.0, min(1.0, observed / required))
        score = round(ratio * float(ind.weight), 3)
        ind_rows.append({
            "code": ind.code, "name": ind.name, "pillar": ind.pillar, "weight": ind.weight,
            "orientation": ind.orientation, "critical": bool(ind.critical), "applicable": True,
            "observed": round(observed, 4), "required": ind.required_performance, "ratio": round(ratio, 4),
            "score": score, "max_weight": ind.weight, "evidence_status": ev["evidence_status"],
            "sources": ev["sources"], "note": ev.get("note", ""), "measured": round(observed, 4),
        })

    pillar_rows: List[dict] = []
    total_raw = 0.0
    included_weight = 0.0
    for p in pillars:
        rows = [r for r in ind_rows if r["pillar"] == p.code]
        applicable = [r for r in rows if r["applicable"]]
        w_app = sum(float(r["weight"]) for r in applicable)
        s_app = sum(float(r["score"]) for r in applicable)
        included = w_app > 0
        if included:
            pscore = round((s_app / w_app) * float(p.weight), 2)
            total_raw += pscore
            included_weight += float(p.weight)
        else:
            pscore = None
        pillar_rows.append({
            "code": p.code, "name": p.name, "weight": float(p.weight), "score": pscore,
            "max": float(p.weight), "included": included,
            "pct": round(pscore / float(p.weight), 3) if (included and p.weight) else None,
            "applicable_indicators": len(applicable), "total_indicators": len(rows),
            "not_applicable": len(rows) - len(applicable),
            "missing_evidence": sum(1 for r in applicable if r["evidence_status"] == "missing"),
        })
    # Pillars with no applicable indicators are excluded; the total is rescaled onto 100 points.
    total = round(total_raw / included_weight * 100.0, 2) if included_weight > 0 else 0.0
    total_max = 100.0

    applicable_all = [r for r in ind_rows if r["applicable"]]
    w_all = sum(float(r["weight"]) for r in applicable_all)
    w_evidenced = sum(float(r["weight"]) for r in applicable_all if r["evidence_status"] in ("verified", "partial"))
    evidence_completeness = round(w_evidenced / w_all, 3) if w_all else 0.0

    critical_failures = []
    for r in applicable_all:
        if r["critical"] and r["max_weight"] > 0 and (r["score"] / r["max_weight"]) < CRITICAL_GATE_FRACTION:
            critical_failures.append({
                "code": r["code"], "name": r["name"], "score": r["score"], "max_weight": r["max_weight"],
                "pct": round(r["score"] / r["max_weight"], 3),
                "evidence_status": r["evidence_status"], "note": r["note"],
            })
    gate_status = "blocked" if critical_failures else "pass"

    recs = []
    for r in applicable_all:
        ratio = r["ratio"] if r["ratio"] is not None else 0.0
        if r["evidence_status"] == "missing" or ratio < 0.9:
            recs.append({
                "code": r["code"], "indicator": r["name"], "pillar": r["pillar"], "critical": r["critical"],
                "score": r["score"], "max_weight": r["max_weight"], "pct": round(ratio, 3),
                "evidence_status": r["evidence_status"],
                "recommendation": RECOMMENDATIONS.get(r["code"], "Review this indicator against the CareProof standard."),
            })
    recs.sort(key=lambda x: (not x["critical"], x["pct"]))

    result = {
        "patient_id": patient.id, "patient_code": patient.code, "assessed_at": end,
        "period_start": start.date(), "period_end": end.date(),
        "total_score": total, "max_score": total_max, "pillar_scores": pillar_rows,
        "indicator_scores": ind_rows, "evidence_completeness": evidence_completeness,
        "critical_failures": critical_failures, "gate_status": gate_status,
        "score_band": _band(total, gate_status == "blocked", len(critical_failures)),
        "recommendations": recs, "methodology_version": METHODOLOGY_VERSION,
        "data_source": "monitoring_records" if any(r.source == "monitoring_record" for r in ctx.readings) else "live/mixed",
        "created_by": created_by,
    }
    if store:
        row = CareProofAssessment(
            patient_id=patient.id, assessed_at=end, period_start=start.date(), period_end=end.date(),
            total_score=total, max_score=total_max, pillar_scores=pillar_rows, indicator_scores=ind_rows,
            evidence_completeness=evidence_completeness, critical_failures=critical_failures,
            gate_status=gate_status, score_band=result["score_band"], recommendations=recs,
            methodology_version=METHODOLOGY_VERSION, data_source=result["data_source"], created_by=created_by)
        db.add(row)
        db.commit()
        db.refresh(row)
        result["id"] = row.id
    return result
