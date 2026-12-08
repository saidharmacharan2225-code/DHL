import os
import shutil
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="sentinel-test-"))
os.environ.update({
    "SENTINEL_DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
    "SENTINEL_MODEL_DIR": str(_TMP / "models"),
    "SENTINEL_SIM_ENABLED": "false",
    "SENTINEL_SEED_HISTORY": "1200",
    "SENTINEL_SIM_TARGET_ACTIVE": "60",
    "SENTINEL_LOG_LEVEL": "WARNING",
})

from fastapi.testclient import TestClient  # noqa: E402

from app.core.security import login_limiter  # noqa: E402
from app.main import app  # noqa: E402

ADMIN = ("admin@sentinel.local", "Admin#Sentinel2026")
CONTROLLER = ("controller@sentinel.local", "Control#Tower2026")
ANALYST = ("analyst@sentinel.local", "Analyst#Insight2026")


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        from app.db.session import SessionLocal
        from app.sim.engine import Engine, warm_start

        with SessionLocal() as db:
            engine = Engine(11)
            warm_start(db, engine)
            for _ in range(5):
                engine.tick(db)
        yield c
    shutil.rmtree(_TMP, ignore_errors=True)


def _token(client, creds) -> dict:
    login_limiter.reset()
    r = client.post("/api/auth/login", json={"email": creds[0], "password": creds[1]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin_h(client):
    return _token(client, ADMIN)


@pytest.fixture(scope="session")
def controller_h(client):
    return _token(client, CONTROLLER)


@pytest.fixture(scope="session")
def analyst_h(client):
    return _token(client, ANALYST)
