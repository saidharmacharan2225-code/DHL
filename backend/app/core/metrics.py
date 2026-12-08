"""Minimal Prometheus-style metrics without an extra dependency."""

import threading
from collections import defaultdict


class Metrics:
    def __init__(self):
        self._lock = threading.Lock()
        self.counters: dict[tuple[str, tuple], float] = defaultdict(float)
        self.latency_sum: dict[str, float] = defaultdict(float)
        self.latency_count: dict[str, int] = defaultdict(int)
        self.gauges: dict[str, float] = {}

    def inc(self, name: str, value: float = 1.0, **labels) -> None:
        with self._lock:
            self.counters[(name, tuple(sorted(labels.items())))] += value

    def observe(self, name: str, seconds: float) -> None:
        with self._lock:
            self.latency_sum[name] += seconds
            self.latency_count[name] += 1

    def set_gauge(self, name: str, value: float) -> None:
        with self._lock:
            self.gauges[name] = value

    def render(self) -> str:
        lines: list[str] = []
        with self._lock:
            for (name, labels), value in sorted(self.counters.items()):
                label_str = ",".join(f'{k}="{v}"' for k, v in labels)
                lines.append(f"{name}{{{label_str}}} {value}" if label_str else f"{name} {value}")
            for name, total in self.latency_sum.items():
                lines.append(f"{name}_seconds_sum {total:.6f}")
                lines.append(f"{name}_seconds_count {self.latency_count[name]}")
            for name, value in self.gauges.items():
                lines.append(f"{name} {value}")
        return "\n".join(lines) + "\n"


metrics = Metrics()
