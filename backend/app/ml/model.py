"""Delay-risk model: training, evaluation, persistence, inference and explanation.

Two gradient-boosted tree models share one feature vector:
  * a classifier for P(arrival later than promise + grace window)
  * a regressor for the additional delay (hours) still to come on the remaining route
Explanations use group occlusion: each feature group is swapped for its
training median and the change in predicted risk is reported.
"""

import logging
import random
import threading
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    mean_absolute_error,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit

from app.ml.features import FEATURE_GROUPS, FEATURE_NAMES, GROUP_LABELS, Snapshot, snapshot_features
from app.services.routing import remaining_plan_hours
from app.sim.groundtruth import GRACE_HOURS, is_peak

logger = logging.getLogger(__name__)
ALGORITHM = "HistGradientBoosting (classifier + regressor)"


@dataclass
class TrainingSet:
    X: np.ndarray
    y_late: np.ndarray
    y_delay: np.ndarray
    groups: np.ndarray  # source shipment of each snapshot, so a journey never spans train and test


def snapshots_from_record(rec: dict, rng: random.Random, n_samples: int = 2) -> list[tuple[Snapshot, int, float]]:
    """Build training rows from a completed shipment record.

    rec keys: service_level, commodity, weight_kg, value_usd, cross_border, docs_complete,
    legs (with planned_hours), dest_code, month, gt {leg_delays, customs_extra, buffer_h, cond}.
    """
    gt = rec["gt"]
    legs = rec["legs"]
    n = len(legs)
    cond = gt["cond"]
    hub_cong = {h: v[0] for h, v in cond.items()}
    hub_sev = {h: v[1] for h, v in cond.items()}
    delays = gt["leg_delays"]
    max_k = n if rec["cross_border"] else n - 1
    ks = sorted({rng.randint(0, max_k) for _ in range(n_samples)} | {0})
    rows = []
    total_distance = sum(leg["distance_km"] for leg in legs)
    for k in ks:
        remaining = legs[k:]
        customs_pending = rec["cross_border"]
        remaining_hours = remaining_plan_hours(remaining, None, customs_pending)
        slip = sum(delays[:k])
        slack = gt["buffer_h"] - slip
        future = sum(delays[k:]) + (gt["customs_extra"] if rec["cross_border"] else 0.0)
        late = int(future - slack > GRACE_HOURS[rec["service_level"]])
        snap = Snapshot(
            service_level=rec["service_level"], commodity=rec["commodity"], weight_kg=rec["weight_kg"],
            value_usd=rec["value_usd"], cross_border=rec["cross_border"], docs_complete=rec["docs_complete"],
            customs_pending=customs_pending, n_legs_total=n, remaining_legs=remaining,
            remaining_planned_hours=remaining_hours, total_distance_km=total_distance,
            schedule_slack_hours=slack, hub_congestion=hub_cong, hub_severity=hub_sev,
            dest_code=rec["dest_code"], peak=is_peak(rec["month"]),
        )
        rows.append((snap, late, future))
    return rows


def build_training_set(records: list[dict], seed: int = 7) -> TrainingSet:
    rng = random.Random(seed)
    X, yl, yd, groups = [], [], [], []
    for i, rec in enumerate(records):
        for snap, late, future in snapshots_from_record(rec, rng):
            X.append(snapshot_features(snap))
            yl.append(late)
            yd.append(future)
            groups.append(i)
    return TrainingSet(np.asarray(X, dtype=float), np.asarray(yl, dtype=int), np.asarray(yd, dtype=float),
                       np.asarray(groups, dtype=int))


def train_models(ts: TrainingSet, seed: int = 42) -> dict:
    # Split by shipment: snapshots of one journey share most of their features and outcome.
    tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed).split(ts.X, groups=ts.groups))
    X_tr, X_te = ts.X[tr], ts.X[te]
    yl_tr, yl_te = ts.y_late[tr], ts.y_late[te]
    yd_tr, yd_te = ts.y_delay[tr], ts.y_delay[te]
    clf = HistGradientBoostingClassifier(
        max_iter=300, learning_rate=0.06, max_leaf_nodes=31, l2_regularization=1.0,
        early_stopping=True, validation_fraction=0.15, random_state=seed,
    )
    clf.fit(X_tr, yl_tr)
    reg = HistGradientBoostingRegressor(
        loss="absolute_error", max_iter=300, learning_rate=0.06, max_leaf_nodes=31,
        early_stopping=True, validation_fraction=0.15, random_state=seed,
    )
    reg.fit(X_tr, yd_tr)

    proba = clf.predict_proba(X_te)[:, 1]
    pred = (proba >= 0.5).astype(int)
    base_rate = float(yl_te.mean())
    order = np.argsort(-proba)
    top_k = max(1, int(0.1 * len(order)))
    metrics = {
        "roc_auc": round(float(roc_auc_score(yl_te, proba)), 4),
        "pr_auc": round(float(average_precision_score(yl_te, proba)), 4),
        "brier": round(float(brier_score_loss(yl_te, proba)), 4),
        "precision": round(float(precision_score(yl_te, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(yl_te, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(yl_te, pred, zero_division=0)), 4),
        "precision_at_top10pct": round(float(yl_te[order[:top_k]].mean()), 4),
        "late_base_rate": round(base_rate, 4),
        "delay_mae_hours": round(float(mean_absolute_error(yd_te, np.maximum(reg.predict(X_te), 0))), 3),
    }

    # Reliability curve: predicted vs observed late rate per probability decile.
    calibration = []
    bins = np.linspace(0, 1, 11)
    idx = np.digitize(proba, bins[1:-1])
    for b in range(10):
        mask = idx == b
        if mask.sum() >= 5:
            calibration.append({
                "bin": f"{bins[b]:.1f}-{bins[b + 1]:.1f}",
                "predicted": round(float(proba[mask].mean()), 4),
                "observed": round(float(yl_te[mask].mean()), 4),
                "count": int(mask.sum()),
            })

    sample = np.random.default_rng(seed).choice(len(X_te), size=min(1500, len(X_te)), replace=False)
    pi = permutation_importance(clf, X_te[sample], yl_te[sample], scoring="roc_auc", n_repeats=4, random_state=seed)
    importance = sorted(
        ({"feature": name, "importance": round(float(v), 5)} for name, v in zip(FEATURE_NAMES, pi.importances_mean)),
        key=lambda d: -d["importance"],
    )
    baseline = np.median(ts.X, axis=0)
    return {
        "clf": clf, "reg": reg, "baseline": baseline, "metrics": metrics, "calibration": calibration,
        "importance": importance, "n_train": int(len(X_tr)), "n_test": int(len(X_te)),
    }


def save_bundle(bundle: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"clf": bundle["clf"], "reg": bundle["reg"], "baseline": bundle["baseline"],
                 "feature_names": FEATURE_NAMES}, path)


class Predictor:
    """Thread-safe holder for the active model."""

    def __init__(self):
        self._lock = threading.Lock()
        self._bundle: dict | None = None
        self.version: str | None = None

    def load(self, path: str, version: str) -> None:
        bundle = joblib.load(path)
        if bundle.get("feature_names") != FEATURE_NAMES:
            raise ValueError("model artifact feature list does not match code")
        with self._lock:
            self._bundle = bundle
            self.version = version
        logger.info("model loaded", extra={"extra_fields": {"version": version}})

    @property
    def ready(self) -> bool:
        return self._bundle is not None

    def predict(self, snaps: list[Snapshot]) -> tuple[np.ndarray, np.ndarray]:
        if not snaps:
            return np.array([]), np.array([])
        with self._lock:
            bundle = self._bundle
        if bundle is None:
            raise RuntimeError("model not loaded")
        X = np.asarray([snapshot_features(s) for s in snaps], dtype=float)
        p = bundle["clf"].predict_proba(X)[:, 1]
        d = np.maximum(bundle["reg"].predict(X), 0.0)
        return p, d

    def explain(self, snap: Snapshot, top: int = 4) -> list[dict]:
        return self.explain_batch([snap], top)[0]

    def explain_batch(self, snaps: list[Snapshot], top: int = 4) -> list[list[dict]]:
        """Group-occlusion attributions for many snapshots with one model call."""
        with self._lock:
            bundle = self._bundle
        if bundle is None or not snaps:
            return [[] for _ in snaps]
        groups = list(FEATURE_GROUPS)
        idx = {g: [FEATURE_NAMES.index(n) for n in FEATURE_GROUPS[g]] for g in groups}
        X = np.asarray([snapshot_features(s) for s in snaps], dtype=float)
        stacked = [X]
        for g in groups:
            xv = X.copy()
            xv[:, idx[g]] = bundle["baseline"][idx[g]]
            stacked.append(xv)
        p = bundle["clf"].predict_proba(np.vstack(stacked))[:, 1].reshape(len(groups) + 1, len(snaps))
        out = []
        for j in range(len(snaps)):
            factors = [{"factor": g, "label": GROUP_LABELS[g], "impact": round(float(p[0, j] - p[k + 1, j]), 4)}
                       for k, g in enumerate(groups)]
            factors.sort(key=lambda f: -f["impact"])
            out.append([f for f in factors if abs(f["impact"]) >= 0.005][:top])
        return out


predictor = Predictor()
