"""Request-driven simulation for serverless hosts.

A serverless function can't keep a background loop running, so in "on_demand"
mode the world advances when requests arrive instead: each time, it runs one
tick covering the wall time since the last tick (capped, so a long idle spell
doesn't jump the world days ahead). The open event stream calls this too, so
the simulation keeps moving while someone is watching.
"""

import logging
import threading
import time

from app.core.config import get_settings
from app.core.metrics import metrics
from app.db.session import SessionLocal
from app.sim.engine import Engine

logger = logging.getLogger(__name__)


class OnDemandTicker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last = time.monotonic()
        self._engine: Engine | None = None

    def maybe_tick(self) -> bool:
        s = get_settings()
        elapsed = time.monotonic() - self._last
        if elapsed < s.sim_tick_seconds:
            return False
        if not self._lock.acquire(blocking=False):
            return False  # another request is already ticking
        try:
            elapsed = time.monotonic() - self._last
            if elapsed < s.sim_tick_seconds:
                return False
            if self._engine is None:
                self._engine = Engine(s.random_seed + 1)
            owed = min(elapsed / s.sim_tick_seconds, s.sim_max_catchup_ticks)
            minutes = max(1, round(owed * s.sim_minutes_per_tick))
            with SessionLocal() as db:
                self._engine.tick(db, minutes=minutes)
            self._engine.flush_events()
            return True
        except Exception:
            logger.exception("on-demand tick failed")
            metrics.inc("sim_tick_errors_total")
            return False
        finally:
            self._last = time.monotonic()
            self._lock.release()


ticker = OnDemandTicker()
