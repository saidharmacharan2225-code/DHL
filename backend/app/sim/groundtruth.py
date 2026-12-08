"""Ground-truth delay generator for the synthetic world.

This is the hidden "physics" of the simulation. Historical shipments and live
shipments both draw their real delays from these functions. The ML model never
sees them directly: it has to learn the relationships from observed features
and outcomes, the same way a model trained on real tracking history would.
"""

import math
import random

PEAK_MONTHS = {11, 12}
MODE_BIAS = {"air": -0.25, "road": 0.0, "rail": 0.25, "ocean": 0.45}
MODE_DELAY_MEAN_H = {"air": 9.0, "road": 6.0, "rail": 16.0, "ocean": 40.0}
SENSITIVE_COMMODITIES = {"pharma", "perishables", "electronics"}
GRACE_HOURS = {"express": 3.0, "standard": 6.0, "economy": 12.0}


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def sample_leg_delay(rng: random.Random, mode: str, cong_from: float, cong_to: float, severity: float,
                     reliability: float, peak: bool) -> tuple[float, str | None]:
    cong = (cong_from + cong_to) / 2
    logit = -4.0 + 1.8 * cong + 3.4 * severity + 6.0 * (1 - reliability) - 0.6 + 0.45 * peak + MODE_BIAS[mode]
    minor = abs(rng.gauss(0, 0.4))
    if rng.random() >= _sigmoid(logit):
        return round(minor, 2), None
    mean = MODE_DELAY_MEAN_H[mode] * (0.6 + 1.5 * severity + 0.7 * cong)
    delay = rng.expovariate(1.0 / mean) + minor
    drivers = {
        "disruption": 3.2 * severity,
        "congestion": 1.7 * cong,
        "carrier": 6.0 * (1 - reliability) - 0.6,
        "capacity": 0.45 * peak + 0.2,
    }
    return round(delay, 2), max(drivers, key=drivers.get)


def sample_customs_extra(rng: random.Random, docs_complete: bool, commodity: str, dest_severity: float,
                         dest_congestion: float) -> float:
    """Extra hours beyond the planned customs window (0 if cleared on time)."""
    p_hold = 0.03 + 0.48 * (not docs_complete) + 0.10 * (commodity in SENSITIVE_COMMODITIES) \
        + 0.25 * dest_severity + 0.10 * dest_congestion
    if rng.random() < min(p_hold, 0.95):
        mean = 8.0 + 26.0 * (not docs_complete) + 20.0 * dest_severity
        return round(rng.expovariate(1.0 / mean) + 2.0, 2)
    return round(max(0.0, rng.gauss(-0.5, 1.0)), 2)


def is_peak(month: int) -> bool:
    return month in PEAK_MONTHS
