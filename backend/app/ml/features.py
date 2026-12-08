"""Feature engineering shared by training and live inference.

A "snapshot" describes a shipment at one moment: the legs still ahead of it,
the conditions at the hubs on that remaining route, and how much schedule
slack it has left against the promised delivery time.
"""

import math
from dataclasses import dataclass, field

COMMODITIES = ["electronics", "pharma", "automotive", "apparel", "perishables", "industrial", "documents"]
SERVICE_ORD = {"express": 0, "standard": 1, "economy": 2}

FEATURE_NAMES = [
    "rem_has_air", "rem_has_ocean", "rem_has_rail", "rem_has_road",
    "remaining_legs", "n_legs_total", "remaining_planned_hours", "log_distance_km",
    "log_weight_kg", "log_value_usd", "service_level",
    *[f"commodity_{c}" for c in COMMODITIES],
    "cross_border", "docs_complete", "customs_pending", "customs_risk",
    "max_congestion", "mean_congestion", "dest_congestion",
    "max_disruption_severity", "n_disrupted_hubs",
    "min_carrier_reliability", "peak_season", "schedule_slack_hours",
]

FEATURE_GROUPS = {
    "congestion": ["max_congestion", "mean_congestion", "dest_congestion"],
    "disruption": ["max_disruption_severity", "n_disrupted_hubs"],
    "customs": ["cross_border", "docs_complete", "customs_pending", "customs_risk"],
    "schedule_slip": ["schedule_slack_hours"],
    "carrier": ["min_carrier_reliability"],
    "peak_season": ["peak_season"],
    "route": ["rem_has_air", "rem_has_ocean", "rem_has_rail", "rem_has_road", "remaining_legs",
              "n_legs_total", "remaining_planned_hours", "log_distance_km"],
    "cargo": ["log_weight_kg", "log_value_usd", "service_level", *[f"commodity_{c}" for c in COMMODITIES]],
}

GROUP_LABELS = {
    "congestion": "Hub congestion on the remaining route",
    "disruption": "Active disruption at a hub ahead",
    "customs": "Customs clearance and documentation",
    "schedule_slip": "Schedule slack already consumed",
    "carrier": "Carrier reliability on remaining legs",
    "peak_season": "Peak season volume",
    "route": "Route length and number of transfers",
    "cargo": "Cargo profile and service level",
}


@dataclass
class Snapshot:
    service_level: str
    commodity: str
    weight_kg: float
    value_usd: float
    cross_border: bool
    docs_complete: bool
    customs_pending: bool
    n_legs_total: int
    remaining_legs: list[dict]
    remaining_planned_hours: float
    total_distance_km: float
    schedule_slack_hours: float
    hub_congestion: dict[str, float] = field(default_factory=dict)
    hub_severity: dict[str, float] = field(default_factory=dict)
    dest_code: str = ""
    peak: bool = False


def snapshot_features(s: Snapshot) -> list[float]:
    modes = {leg["mode"] for leg in s.remaining_legs}
    hubs = []
    for leg in s.remaining_legs:
        hubs.extend([leg["from"], leg["to"]])
    if s.customs_pending or not hubs:
        hubs.append(s.dest_code)
    hubs = list(dict.fromkeys(hubs))
    congs = [s.hub_congestion.get(h, 0.3) for h in hubs] or [0.3]
    sevs = [s.hub_severity.get(h, 0.0) for h in hubs] or [0.0]
    rels = [leg.get("reliability", 0.9) for leg in s.remaining_legs] or [0.95]
    customs_pending = bool(s.cross_border and s.customs_pending)
    feats = {
        "rem_has_air": float("air" in modes),
        "rem_has_ocean": float("ocean" in modes),
        "rem_has_rail": float("rail" in modes),
        "rem_has_road": float("road" in modes),
        "remaining_legs": float(len(s.remaining_legs)),
        "n_legs_total": float(s.n_legs_total),
        "remaining_planned_hours": float(s.remaining_planned_hours),
        "log_distance_km": math.log1p(s.total_distance_km),
        "log_weight_kg": math.log1p(s.weight_kg),
        "log_value_usd": math.log1p(s.value_usd),
        "service_level": float(SERVICE_ORD[s.service_level]),
        **{f"commodity_{c}": float(s.commodity == c) for c in COMMODITIES},
        "cross_border": float(s.cross_border),
        "docs_complete": float(s.docs_complete),
        "customs_pending": float(customs_pending),
        "customs_risk": float(customs_pending and not s.docs_complete),
        "max_congestion": max(congs),
        "mean_congestion": sum(congs) / len(congs),
        "dest_congestion": s.hub_congestion.get(s.dest_code, 0.3),
        "max_disruption_severity": max(sevs),
        "n_disrupted_hubs": float(sum(1 for v in sevs if v > 0.05)),
        "min_carrier_reliability": min(rels),
        "peak_season": float(s.peak),
        "schedule_slack_hours": float(s.schedule_slack_hours),
    }
    return [feats[name] for name in FEATURE_NAMES]
