"""Model lifecycle: train from the database, register a version, promote, load."""

import logging
import threading
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ModelVersion
from app.ml.model import ALGORITHM, build_training_set, predictor, save_bundle, train_models
from app.sim.world import training_records

logger = logging.getLogger(__name__)
_train_lock = threading.Lock()

# A candidate replaces the active model unless its ROC AUC is clearly worse.
PROMOTION_TOLERANCE = 0.01


class TrainingInProgress(Exception):
    pass


def train_and_register(db: Session, trained_by: str = "system", force_activate: bool = False) -> ModelVersion:
    if not _train_lock.acquire(blocking=False):
        raise TrainingInProgress()
    try:
        records = training_records(db)
        if len(records) < 200:
            raise ValueError(f"not enough delivered shipments to train ({len(records)})")
        ts = build_training_set(records)
        bundle = train_models(ts, seed=get_settings().random_seed)
        n = (db.scalar(select(func.count()).select_from(ModelVersion)) or 0) + 1
        version = f"v{n}"
        path = Path(get_settings().model_dir) / f"delay_risk_{version}.joblib"
        save_bundle(bundle, path)
        mv = ModelVersion(
            version=version, algorithm=ALGORITHM, n_train=bundle["n_train"], n_test=bundle["n_test"],
            metrics=bundle["metrics"], feature_importance=bundle["importance"], calibration=bundle["calibration"],
            artifact_path=str(path), trained_by=trained_by,
        )
        active = db.scalar(select(ModelVersion).where(ModelVersion.is_active.is_(True)))
        promote = force_activate or active is None or \
            bundle["metrics"]["roc_auc"] >= active.metrics.get("roc_auc", 0) - PROMOTION_TOLERANCE
        db.add(mv)
        db.flush()
        if promote:
            activate(db, mv)
        db.commit()
        logger.info("model trained", extra={"extra_fields": {"version": version, "promoted": promote, **bundle["metrics"]}})
        return mv
    finally:
        _train_lock.release()


def activate(db: Session, mv: ModelVersion) -> None:
    for other in db.scalars(select(ModelVersion).where(ModelVersion.is_active.is_(True))).all():
        other.is_active = False
    mv.is_active = True
    db.flush()
    path = resolve_artifact(mv)
    if path is None:
        raise FileNotFoundError(f"model file for {mv.version} is missing")
    predictor.load(str(path), mv.version)


def resolve_artifact(mv: ModelVersion) -> Path | None:
    """The stored path may come from another machine (a seed snapshot), so fall back to the model store."""
    stored = Path(mv.artifact_path)
    for candidate in (stored, Path(get_settings().model_dir) / Path(mv.artifact_path.replace("\\", "/")).name):
        if candidate.exists():
            return candidate
    return None


def load_active(db: Session) -> bool:
    mv = db.scalar(select(ModelVersion).where(ModelVersion.is_active.is_(True)))
    path = resolve_artifact(mv) if mv else None
    if path is None:
        return False
    predictor.load(str(path), mv.version)
    return True
