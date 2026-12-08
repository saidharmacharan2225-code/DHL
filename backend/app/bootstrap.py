"""First-run setup: migrations, reference network, accounts, history and the first model."""

import logging
import random
import shutil
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import BACKEND_ROOT, get_settings
from app.core.security import hash_password
from app.db.models import AuditLog, Shipment, User
from app.db.session import SessionLocal
from app.services.training import load_active, train_and_register
from app.sim.world import ensure_network, generate_history, get_sim_clock, reset_graph_cache

logger = logging.getLogger(__name__)

DEMO_USERS = [
    ("controller@sentinel.local", "Priya Raman", "controller", "Control#Tower2026"),
    ("analyst@sentinel.local", "Jonas Weber", "analyst", "Analyst#Insight2026"),
]


def run_migrations(database_url: str | None = None) -> None:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url or get_settings().database_url)
    command.upgrade(cfg, "head")


def ensure_users(db: Session) -> None:
    s = get_settings()
    if db.scalar(select(func.count()).select_from(User)):
        return
    db.add(User(email=s.bootstrap_admin_email, full_name="Ops Administrator", role="admin",
                hashed_password=hash_password(s.bootstrap_admin_password)))
    if s.seed_demo_users:
        for email, name, role, pw in DEMO_USERS:
            db.add(User(email=email, full_name=name, role=role, hashed_password=hash_password(pw)))
    db.add(AuditLog(action="system.bootstrap", entity_type="system", detail={"users_seeded": True}))
    db.flush()


def restore_snapshot() -> bool:
    """Copy a pre-built database and model store into place if the database doesn't exist yet."""
    s = get_settings()
    if not s.seed_snapshot_dir or not s.database_url.startswith("sqlite:///"):
        return False
    src = Path(s.seed_snapshot_dir)
    db_path = Path(s.database_url.removeprefix("sqlite:///"))
    if db_path.exists() or not (src / "sentinel.db").exists():
        return False
    db_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src / "sentinel.db", db_path)
    if (src / "model_store").is_dir():
        shutil.copytree(src / "model_store", s.model_dir, dirs_exist_ok=True)
    logger.info("restored seed snapshot", extra={"extra_fields": {"from": str(src), "to": str(db_path)}})
    return True


def bootstrap(seed_history: int | None = None, train: bool = True) -> None:
    s = get_settings()
    restore_snapshot()
    Path(s.model_dir).mkdir(parents=True, exist_ok=True)
    run_migrations()
    reset_graph_cache()
    rng = random.Random(s.random_seed)
    with SessionLocal() as db:
        ensure_network(db, rng)
        ensure_users(db)
        now, _ = get_sim_clock(db)
        n_hist = db.scalar(select(func.count()).select_from(Shipment).where(Shipment.is_historical.is_(True))) or 0
        target = s.seed_history if seed_history is None else seed_history
        if n_hist == 0 and target > 0:
            logger.info("generating synthetic history", extra={"extra_fields": {"count": target}})
            generate_history(db, target, rng, now)
        db.commit()
        if train and not load_active(db):
            train_and_register(db, trained_by="bootstrap", force_activate=True)
