"""Vercel entry point: serves the FastAPI app from backend/ as one Python function.

Serverless instances have no long-running process and only /tmp is writable, so
the defaults below make the API start from the bundled seed snapshot in /tmp and
advance the simulation on incoming requests instead of a background loop. Any of
them can be overridden with project environment variables.
"""

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

os.environ.setdefault("SENTINEL_DATABASE_URL", "sqlite:////tmp/sentinel/sentinel.db")
os.environ.setdefault("SENTINEL_MODEL_DIR", "/tmp/sentinel/model_store")
os.environ.setdefault("SENTINEL_SEED_SNAPSHOT_DIR", str(BACKEND / "seed"))
os.environ.setdefault("SENTINEL_SIM_MODE", "on_demand")
os.environ.setdefault("SENTINEL_CORS_ORIGINS", "[]")

from app.main import app  # noqa: E402

__all__ = ["app"]
