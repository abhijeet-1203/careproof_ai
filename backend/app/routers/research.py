from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import ResearchEvidence, ResearchProtocol, SystemSetting, Patient, CareProofAssessment, Equipment, Caregiver, Alert, VitalReading
from ..schemas import EvidenceCreate, ProtocolUpdate
from ..deps import get_current_user, require_roles
from ..security import utcnow
from ..audit import log_action
from ..ml.predict import get_metadata
from ..services.competency import caregiver_competency
from .helpers import latest_assessment_map

router = APIRouter(prefix="/api/research", tags=["research"])


def _ev(e: ResearchEvidence) -> dict:
    return {"id": e.id, "ref_code": e.ref_code, "title": e.title, "authors": e.authors, "year": e.year,
            "journal_or_org": e.journal_or_org, "doi_or_url": e.doi_or_url, "category": e.category,
            "key_findings": e.key_findings, "limitations": e.limitations, "relevance": e.relevance,
            "relevance_to_careproof": e.relevance, "verified": e.verified}


@router.get("/evidence")
def list_evidence(category: str = "", user=Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(ResearchEvidence)
    if category:
        q = q.filter(ResearchEvidence.category == category)
    return [_ev(e) for e in q.order_by(ResearchEvidence.ref_code).all()]


@router.post("/evidence", status_code=201)
def add_evidence(body: EvidenceCreate, request: Request, user=Depends(require_roles("admin", "researcher")),
                 db: Session = Depends(get_db)):
    n = db.query(ResearchEvidence).count()
    e = ResearchEvidence(ref_code=f"EV-{n + 1:02d}", title=body.title, authors=body.authors, year=body.year,
                         journal_or_org=body.journal_or_org, doi_or_url=body.doi_or_url, category=body.category,
                         key_findings=body.key_findings, limitations=body.limitations, relevance=body.relevance,
                         verified=False)
    db.add(e); db.flush()
    log_action(db, user, "evidence_added", "research_evidence", e.id, e.title[:120],
               request.client.host if request.client else None, commit=False)
    db.commit(); db.refresh(e)
    return _ev(e)


@router.patch("/evidence/{evidence_id}")
def update_evidence(evidence_id: int, body: EvidenceCreate, request: Request,
                    user=Depends(require_roles("admin", "researcher")), db: Session = Depends(get_db)):
    e = db.query(ResearchEvidence).filter(ResearchEvidence.id == evidence_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Evidence entry not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(e, k, v)
    e.verified = True
    log_action(db, user, "evidence_updated", "research_evidence", e.id, e.title[:120],
               request.client.host if request.client else None, commit=False)
    db.commit()
    return _ev(e)


@router.get("/protocol")
def get_protocol(user=Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.query(ResearchProtocol).first()
    if not p:
        return {"sections": {}, "status": "proposed", "updated_at": None, "updated_by": None}
    return {"sections": p.sections or {}, "status": p.status, "updated_at": p.updated_at.isoformat() + "Z" if p.updated_at else None,
            "updated_by": p.updated_by,
            "note": "PROPOSED methodology only. No human-subject data collected, no ethics approval obtained."}


@router.put("/protocol")
def put_protocol(body: ProtocolUpdate, request: Request, user=Depends(require_roles("admin", "researcher")),
                 db: Session = Depends(get_db)):
    p = db.query(ResearchProtocol).first()
    if not p:
        p = ResearchProtocol()
        db.add(p)
    p.sections = body.sections
    p.status = body.status or "proposed"
    p.updated_at = utcnow()
    p.updated_by = f"{user.name} ({user.email})"
    log_action(db, user, "research_protocol_updated", "research_protocol", p.id, f"status={p.status}",
               request.client.host if request.client else None, commit=False)
    db.commit()
    return {"ok": True, "updated_at": p.updated_at.isoformat() + "Z"}


def _pearson(pairs):
    if len(pairs) < 3:
        return None
    xs = [x for x, _ in pairs]; ys = [y for _, y in pairs]
    mx = sum(xs) / len(xs); my = sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in pairs)
    den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
    return round(num / den, 3) if den else None


@router.get("/pilot-analysis")
def pilot_analysis(user=Depends(get_current_user), db: Session = Depends(get_db)):
    from ..models import OutcomeRecord
    seed = db.query(SystemSetting).filter(SystemSetting.key == "seed_stats").first()
    seed_stats = seed.value if seed else {}
    meta = get_metadata()
    pats = {p.id: p for p in db.query(Patient).all()}
    amap = latest_assessment_map(db)
    assessments = list(amap.values())
    scores = [a.total_score for a in assessments]
    tier_groups, band_groups, pairs_sat, pairs_adh = {}, {}, [], []
    for a in assessments:
        p = pats.get(a.patient_id)
        b = "Critical gate blocked" if a.gate_status == "blocked" else ("Band A (>=85)" if a.total_score >= 85 else "Band B (70-84)" if a.total_score >= 70 else "Band C (<70)")
        band_groups[b] = band_groups.get(b, 0) + 1
        if p:
            tier_groups.setdefault(p.tier, []).append(a.total_score)
            o = db.query(OutcomeRecord).filter(OutcomeRecord.patient_id == p.id).order_by(OutcomeRecord.recorded_at.desc()).first()
            if o:
                pairs_sat.append((a.total_score, o.satisfaction or 0))
                pairs_adh.append((a.total_score, o.care_plan_adherence_pct or 0))
    pillar_values = {}
    for a in assessments:
        for p in (a.pillar_scores or []):
            if p.get("included"):
                pillar_values.setdefault(p["code"], []).append((p["score"] / p["max"]) * 100)
    comps = [caregiver_competency(db, c) for c in db.query(Caregiver).all()]
    eq_total = db.query(Equipment).count()
    eq_ok = db.query(Equipment).filter(Equipment.status == "operational").count()
    alerts = db.query(Alert).all()
    acked = sum(1 for a in alerts if a.acknowledged_at and (a.acknowledged_at - a.created_at).total_seconds() <= 4 * 3600)
    readings = db.query(func.count(VitalReading.id)).scalar() or 0
    return {
        "data_type": "Pilot analytics on the platform monitoring dataset - not clinical research findings",
        "dataset": seed_stats,
        "readings_in_database": readings,
        "careproof": {
            "assessed_patients": len(assessments),
            "mean_score": round(sum(scores) / len(scores), 1) if scores else 0,
            "median_score": sorted(scores)[len(scores) // 2] if scores else 0,
            "min_score": min(scores) if scores else 0, "max_score": max(scores) if scores else 0,
            "blocked": sum(1 for a in assessments if a.gate_status == "blocked"),
            "bands": band_groups,
            "pillar_means_pct": {k: round(sum(v) / len(v), 1) for k, v in pillar_values.items()},
        },
        "tier_comparison": {t: {"n": len(v), "mean": round(sum(v) / len(v), 1)} for t, v in sorted(tier_groups.items())},
        "ml": {
            "model_version": meta.get("model_version"), "trained_at": meta.get("trained_at"),
            "selected_classifier": meta.get("selected_classifier"),
            "dataset": {k: meta["dataset"][k] for k in ("rows", "patients", "train_rows", "test_rows", "class_balance", "split")},
            "random_forest": {k: meta["models"]["risk_random_forest"].get(k) for k in ("accuracy", "macro_precision", "macro_recall", "macro_f1", "roc_auc_ovr_macro")},
            "logistic_regression": {k: meta["models"]["risk_logistic_regression"].get(k) for k in ("accuracy", "macro_f1", "roc_auc_ovr_macro")},
            "isolation_forest": {k: meta["models"]["anomaly_isolation_forest"].get(k) for k in ("precision", "recall", "f1", "false_positive_rate")},
            "trend": {k: meta["trend_model"].get(k) for k in ("precision", "recall", "f1")},
            "missingness": meta.get("missingness_model"),
            "limitations": meta.get("limitations"),
        },
        "equipment": {"total": eq_total, "operational": eq_ok, "operational_pct": round(eq_ok / eq_total * 100, 1) if eq_total else 0},
        "caregivers": {"total": len(comps), "mean_competency": round(sum(c["competency_score"] for c in comps) / len(comps), 1) if comps else 0,
                       "fully_validated_practical": sum(1 for c in comps if c["validated_practical_categories"] == 9)},
        "alerts": {"total": len(alerts), "acknowledged_within_4h": acked,
                   "within_4h_pct": round(acked / len(alerts) * 100, 1) if alerts else 0},
        "associations": {
            "careproof_vs_satisfaction_pearson_r": _pearson(pairs_sat), "n": len(pairs_sat),
            "careproof_vs_adherence_pearson_r": _pearson(pairs_adh),
            "note": "Descriptive association only. Reflected by the dataset design; NOT evidence of causation.",
        },
        "limitations": [
            "Computed on the platform monitoring dataset generated from operational rules.",
            "No human-subject data, ethics approval or consent is represented.",
            "Scores, thresholds and weights are provisional and require clinical review.",
        ],
    }
