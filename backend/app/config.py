import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
DATA_DIR = Path(os.getenv("CAREPROOF_DATA_DIR", str(BACKEND_DIR / "data")))
MODELS_DIR = Path(os.getenv("CAREPROOF_MODELS_DIR", str(REPO_DIR / "models")))
DATASETS_DIR = Path(os.getenv("CAREPROOF_DATASETS_DIR", str(REPO_DIR / "datasets")))
REPORTS_DIR = DATA_DIR / "reports"
for d in (DATA_DIR, MODELS_DIR, DATASETS_DIR / "synthetic", REPORTS_DIR):
    d.mkdir(parents=True, exist_ok=True)

DB_URL = os.getenv("CAREPROOF_DB_URL", f"sqlite:///{DATA_DIR / 'careproof.db'}")
JWT_SECRET = os.getenv("CAREPROOF_JWT_SECRET", "careproof-dev-secret-change-in-production")
JWT_ALG = "HS256"
JWT_TTL_HOURS = int(os.getenv("CAREPROOF_JWT_TTL_HOURS", "12"))
ALLOWED_ORIGINS = os.getenv("CAREPROOF_CORS_ORIGINS", "*").split(",")

# Rate limits (requests per minute, per client IP, in-process)
RATE_LIMIT_GENERAL_PER_MIN = int(os.getenv("CAREPROOF_RATE_LIMIT", "600"))
RATE_LIMIT_AUTH_PER_MIN = int(os.getenv("CAREPROOF_AUTH_RATE_LIMIT", "30"))

DATASET_NOTICE = "CareProof AI - decision-support prototype. Not a substitute for clinical judgement; not for clinical use."
METHODOLOGY_VERSION = "careproof-standard-1.0-proposed"
MODEL_VERSION = "1.0.0"

# Freshness: a reading is "fresh" if received/recorded within this many minutes
FRESHNESS_MINUTES = int(os.getenv("CAREPROOF_FRESHNESS_MINUTES", "90"))
DELAY_TOLERANCE_MINUTES = int(os.getenv("CAREPROOF_DELAY_TOLERANCE_MINUTES", "20"))

ROLES = ["admin", "doctor", "nurse", "caregiver", "researcher"]
