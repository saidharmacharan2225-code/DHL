import random

import numpy as np

from app.ml.features import FEATURE_NAMES, Snapshot, snapshot_features
from app.ml.model import Predictor, build_training_set, save_bundle, snapshots_from_record, train_models


def _snap(**kw) -> Snapshot:
    base = dict(
        service_level="express", commodity="electronics", weight_kg=20, value_usd=5000, cross_border=True,
        docs_complete=True, customs_pending=True, n_legs_total=2,
        remaining_legs=[{"from": "LEJ", "to": "FRA", "mode": "road", "reliability": 0.92, "planned_hours": 8, "distance_km": 400}],
        remaining_planned_hours=15, total_distance_km=800, schedule_slack_hours=2,
        hub_congestion={"LEJ": 0.3, "FRA": 0.3}, hub_severity={}, dest_code="FRA", peak=False,
    )
    base.update(kw)
    return Snapshot(**base)


def test_feature_vector_shape_and_values():
    v = snapshot_features(_snap(hub_severity={"FRA": 0.8}, docs_complete=False))
    assert len(v) == len(FEATURE_NAMES)
    f = dict(zip(FEATURE_NAMES, v))
    assert f["max_disruption_severity"] == 0.8
    assert f["customs_risk"] == 1.0
    assert f["rem_has_road"] == 1.0 and f["rem_has_air"] == 0.0


def test_snapshot_rows_label_matches_definition():
    rec = {
        "service_level": "standard", "commodity": "apparel", "weight_kg": 100, "value_usd": 2000,
        "cross_border": False, "docs_complete": True, "dest_code": "B", "month": 3,
        "legs": [{"from": "A", "to": "B", "mode": "road", "reliability": 0.9, "planned_hours": 10, "distance_km": 500}],
        "gt": {"leg_delays": [20.0], "customs_extra": 0.0, "buffer_h": 4.0, "cond": {"A": [0.3, 0], "B": [0.3, 0]}},
    }
    rows = snapshots_from_record(rec, random.Random(0))
    snap, late, future = rows[0]
    assert future == 20.0 and late == 1  # 20 h delay minus 4 h buffer > 6 h grace
    rec["gt"]["leg_delays"] = [5.0]
    assert snapshots_from_record(rec, random.Random(0))[0][1] == 0


def test_training_learns_signal_and_explains(client, tmp_path):
    from app.db.session import SessionLocal
    from app.sim.world import training_records

    with SessionLocal() as db:
        records = training_records(db)
    ts = build_training_set(records)
    assert ts.X.shape[1] == len(FEATURE_NAMES)
    bundle = train_models(ts)
    assert bundle["metrics"]["roc_auc"] > 0.75, bundle["metrics"]
    assert bundle["calibration"]
    path = tmp_path / "m.joblib"
    save_bundle(bundle, path)
    p = Predictor()
    p.load(str(path), "test")
    risky = _snap(hub_severity={"FRA": 0.95, "LEJ": 0.9}, docs_complete=False, schedule_slack_hours=-12, peak=True)
    safe = _snap(schedule_slack_hours=10)
    probs, delays = p.predict([risky, safe])
    assert probs[0] > probs[1]
    assert np.all(delays >= 0)
    factors = p.explain(risky)
    assert factors and factors[0]["impact"] > 0
    assert {f["factor"] for f in factors} & {"disruption", "customs", "schedule_slip"}
