import os, shutil, sys, tempfile
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Tests run against a throwaway copy of the seeded database and relaxed rate limits.
_src = ROOT / "data" / "careproof.db"
_tmpdir = Path(tempfile.mkdtemp(prefix="careproof_test_", dir=str(ROOT / "data")))
_db = _tmpdir / "test_careproof.db"
if _src.exists():
    shutil.copy(_src, _db)
os.environ["CAREPROOF_DB_URL"] = f"sqlite:///{_db}"
os.environ["CAREPROOF_AUTH_RATE_LIMIT"] = "1000"
os.environ["CAREPROOF_RATE_LIMIT"] = "100000"
os.environ["CAREPROOF_DATA_DIR"] = str(_tmpdir)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def tokens(client):
    out = {}
    creds = {"admin": ("admin@careproof.local", "Admin@123"), "doctor": ("doctor@careproof.local", "Doctor@123"),
             "nurse": ("nurse@careproof.local", "Nurse@123"), "caregiver": ("caregiver@careproof.local", "Caregiver@123"),
             "researcher": ("researcher@careproof.local", "Research@123")}
    for role, (email, pw) in creds.items():
        r = client.post("/api/auth/login", json={"email": email, "password": pw})
        assert r.status_code == 200, r.text
        out[role] = {"Authorization": f"Bearer {r.json()['token']}"}
    return out
