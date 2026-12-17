"""Caregiver competency scoring (theory vs validated practical competence kept distinct)."""
from datetime import date
from sqlalchemy.orm import Session
from ..models import Caregiver, CaregiverTraining, CaregiverAssessment

CATEGORIES = [
    ("basic_patient_care", "Basic patient care"),
    ("infection_prevention", "Infection prevention"),
    ("vital_signs", "Vital-sign measurement"),
    ("medication_safety", "Medication safety"),
    ("emergency_response", "Emergency response"),
    ("equipment_operation", "Equipment operation"),
    ("patient_communication", "Patient communication"),
    ("clinical_documentation", "Clinical documentation"),
    ("privacy_confidentiality", "Patient privacy & confidentiality"),
]


def caregiver_competency(db: Session, cg: Caregiver, as_of: date = None) -> dict:
    as_of = as_of or date.today()
    trainings = db.query(CaregiverTraining).filter(CaregiverTraining.caregiver_id == cg.id).all()
    assessments = db.query(CaregiverAssessment).filter(CaregiverAssessment.caregiver_id == cg.id).all()

    best_training = {}
    for t in trainings:
        cur = best_training.get(t.category)
        if cur is None or (t.completed_at and cur.completed_at and t.completed_at > cur.completed_at):
            best_training[t.category] = t

    latest_theory, latest_practical = {}, {}
    for a in assessments:
        target = latest_theory if a.method == "theory_quiz" else latest_practical
        cur = target.get(a.category)
        if cur is None or a.assessed_at > cur.assessed_at:
            target[a.category] = a

    categories = []
    gap_list = []
    for code, label in CATEGORIES:
        th = latest_theory.get(code)
        pr = latest_practical.get(code)
        tr = best_training.get(code)
        theory = round(th.score, 1) if th else None
        practical = round(pr.score, 1) if pr else None
        practical_valid = bool(pr and pr.is_validated and pr.assessor_qualification
                               and (pr.expires_at is None or pr.expires_at >= as_of) and pr.score >= 70)
        practical_expired = bool(pr and pr.expires_at is not None and pr.expires_at < as_of)
        practical_unvalidated = bool(pr and not (pr.is_validated and pr.assessor_qualification))
        training_current = bool(tr and (tr.expires_at is None or tr.expires_at >= as_of))
        # Category competency: practical competence carries 60%, theory 40%.
        # Without a validated practical assessment, only the theory component (max 40%) can be credited.
        if practical_valid and theory is not None:
            score = 0.4 * theory + 0.6 * practical
        elif practical_valid and theory is None:
            score = 0.6 * practical
        elif theory is not None:
            score = 0.4 * theory
        else:
            score = 0.0
        status = "competent" if (practical_valid and (theory is None or theory >= 70)) else ("theory_only" if theory is not None else "not_assessed")
        categories.append({
            "category": code, "label": label, "score": round(score, 1),
            "theory_score": theory, "theory_at": th.assessed_at.isoformat() if th else None,
            "practical_score": practical,
            "practical_validated": practical_valid,
            "practical_unvalidated": practical_unvalidated,
            "practical_expired": practical_expired,
            "assessor_name": pr.assessor_name if pr else None,
            "assessor_qualification": pr.assessor_qualification if pr else None,
            "practical_at": pr.assessed_at.isoformat() if pr else None,
            "training_current": training_current,
            "training_expires_at": str(tr.expires_at) if (tr and tr.expires_at) else None,
            "status": status,
        })
        if not practical_valid and not practical_expired and not practical_unvalidated:
            gap_list.append({"category": code, "label": label, "type": "missing_practical",
                             "recommendation": "Schedule a practical assessment by a qualified assessor."})
        elif practical_unvalidated:
            gap_list.append({"category": code, "label": label, "type": "unvalidated_practical",
                             "recommendation": "Practical assessment exists but is not validated by a qualified assessor."})
        elif practical_expired:
            gap_list.append({"category": code, "label": label, "type": "expired_practical",
                             "recommendation": "Practical assessment expired - re-assess."})
        if not training_current:
            gap_list.append({"category": code, "label": label, "type": "training_expired_or_missing",
                             "recommendation": "Complete or renew mandatory training."})
        if theory is not None and theory < 70:
            gap_list.append({"category": code, "label": label, "type": "low_theory_score",
                             "recommendation": "Assign a knowledge refresher (score below 70)."})

    score = round(sum(c["score"] for c in categories) / len(categories), 1)
    validated = sum(1 for c in categories if c["practical_validated"])
    training_ok = sum(1 for c in categories if c["training_current"])
    quals = cg.qualifications or []
    return {
        "caregiver_id": cg.id, "code": cg.code, "name": cg.name, "role": cg.role,
        "status": cg.status, "experience_years": cg.experience_years,
        "qualifications": quals, "qualifications_verified": sum(1 for q in quals if q.get("verified")),
        "competency_score": score,
        "validated_practical_categories": validated, "categories_total": len(CATEGORIES),
        "training_current_categories": training_ok,
        "theory_avg": round(sum(c["theory_score"] for c in categories if c["theory_score"] is not None) /
                            max(1, sum(1 for c in categories if c["theory_score"] is not None)), 1),
        "practical_validated_avg": round(sum(c["practical_score"] for c in categories if c["practical_validated"]) /
                                         max(1, validated), 1) if validated else None,
        "categories": categories, "gaps": gap_list,
        "method_note": ("Competency score = mean over 9 categories of (0.4 x theory + 0.6 x practical when a "
                        "validated practical assessment by a qualified assessor is current; otherwise theory x 0.4 only). "
                        "Theory scores are not treated as demonstrated practical competence."),
    }
