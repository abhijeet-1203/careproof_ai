"""One-shot bootstrap: seed synthetic data, train models, run baseline assessments."""
from .config import MODELS_DIR
from .database import Base, engine, SessionLocal


def bootstrap(force_reset: bool = False, log=print):
    from . import seed
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        needs_seed = force_reset or db.query(seed.Patient).count() == 0
        if needs_seed:
            log("Initialising monitoring dataset ...")
            stats = seed.seed_all(db, reset=True)
            log(f"Seed complete: {stats}")
    finally:
        db.close()
    if force_reset or not (MODELS_DIR / "metadata.json").exists():
        from .ml.train import train
        log("Training models ...")
        meta = train()
        log(f"Training complete: selected={meta['selected_classifier']} rf_f1={meta['models']['risk_random_forest']['macro_f1']}")
    db = SessionLocal()
    try:
        from .models import RiskAssessment, CareProofAssessment
        if force_reset or db.query(RiskAssessment).count() == 0 or db.query(CareProofAssessment).count() == 0:
            if db.query(RiskAssessment).count() == 0 or force_reset:
                log("Running risk analyses and CareProof assessments ...")
                res = seed.run_assessments(db)
                log(f"Assessments complete: {res}")
            elif db.query(CareProofAssessment).count() == 0:
                from .services.careproof_engine import assess_patient
                for p in db.query(seed.Patient).all():
                    assess_patient(db, p, created_by="system")
                log("CareProof assessments complete")
    finally:
        db.close()


def reset_demo():
    """Reset only the synthetic demo dataset + derived rows, keeping users, standards and settings."""
    return bootstrap(force_reset=True)


if __name__ == "__main__":
    bootstrap()
