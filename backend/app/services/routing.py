"""Multi-modal route planning over the lane graph.

Dijkstra finds the best path for a weighted objective (time, cost, CO2e and a
penalty for passing through disrupted hubs). Yen's algorithm enumerates the
k best loop-free alternatives for the mitigation planner.
"""

import heapq
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from app.sim.network_data import leg_co2e_kg

SERVICE_MODES = {
    "express": {"air", "road"},
    "standard": {"air", "road", "rail", "ocean"},
    "economy": {"road", "rail", "ocean"},
}

# Objective weights per service level: hours, dollars per kg, kg CO2e per kg.
SERVICE_WEIGHTS = {
    "express": (1.0, 2.0, 0.0),
    "standard": (0.25, 60.0, 4.0),
    "economy": (0.04, 400.0, 8.0),
}

CUSTOMS_PLANNED_HOURS = 4.0
CONNECTION_BUFFER_HOURS = 2.0
DELIVERY_HOURS = 3.0


def remaining_plan_hours(legs_ahead: list[dict], first_leg_left: float | None, cross_border_pending: bool) -> float:
    """Planned hours still needed: legs, connections, customs window and final delivery."""
    if not legs_ahead:
        return (CUSTOMS_PLANNED_HOURS if cross_border_pending else 0.0) + DELIVERY_HOURS
    hours = [leg["planned_hours"] for leg in legs_ahead]
    if first_leg_left is not None:
        hours[0] = max(0.0, first_leg_left)
    return sum(hours) + CONNECTION_BUFFER_HOURS * (len(legs_ahead) - 1) \
        + (CUSTOMS_PLANNED_HOURS if cross_border_pending else 0.0) + DELIVERY_HOURS


@dataclass(frozen=True)
class Edge:
    origin: str
    dest: str
    mode: str
    distance_km: float
    transit_hours: float
    cost_per_kg: float
    carrier: str
    reliability: float


@dataclass
class Graph:
    adj: dict[str, list[Edge]] = field(default_factory=dict)

    @classmethod
    def from_lanes(cls, lanes: Iterable[dict]) -> "Graph":
        g = cls()
        for ln in lanes:
            e = Edge(
                ln["origin_code"], ln["dest_code"], ln["mode"], ln["distance_km"],
                ln["transit_hours"], ln["cost_per_kg"], ln["carrier"], ln["reliability"],
            )
            g.adj.setdefault(e.origin, []).append(e)
            g.adj.setdefault(e.dest, [])
        return g


WeightFn = Callable[[Edge], float]


def make_weight(service_level: str, weight_kg: float, hub_penalty: dict[str, float] | None = None,
                weights: tuple[float, float, float] | None = None) -> WeightFn:
    w_t, w_c, w_e = weights or SERVICE_WEIGHTS[service_level]
    penalty = hub_penalty or {}

    def fn(e: Edge) -> float:
        co2_per_kg = leg_co2e_kg(e.mode, e.distance_km, weight_kg) / max(weight_kg, 1e-6)
        base = w_t * e.transit_hours + w_c * e.cost_per_kg + w_e * co2_per_kg + 0.5
        return base + penalty.get(e.dest, 0.0) + 0.5 * penalty.get(e.origin, 0.0)

    return fn


def dijkstra(graph: Graph, src: str, dst: str, weight: WeightFn, modes: set[str],
             banned_edges: set[tuple[str, str, str]] | None = None,
             banned_nodes: set[str] | None = None) -> list[Edge] | None:
    banned_edges = banned_edges or set()
    banned_nodes = banned_nodes or set()
    dist = {src: 0.0}
    prev: dict[str, Edge] = {}
    heap = [(0.0, src)]
    seen = set()
    while heap:
        d, u = heapq.heappop(heap)
        if u in seen:
            continue
        seen.add(u)
        if u == dst:
            break
        for e in graph.adj.get(u, []):
            if e.mode not in modes or e.dest in banned_nodes or (e.origin, e.dest, e.mode) in banned_edges:
                continue
            nd = d + weight(e)
            if nd < dist.get(e.dest, float("inf")):
                dist[e.dest] = nd
                prev[e.dest] = e
                heapq.heappush(heap, (nd, e.dest))
    if dst not in prev and src != dst:
        return None
    path: list[Edge] = []
    node = dst
    while node != src:
        e = prev[node]
        path.append(e)
        node = e.origin
    return list(reversed(path))


def path_cost(path: list[Edge], weight: WeightFn) -> float:
    return sum(weight(e) for e in path)


def k_shortest_paths(graph: Graph, src: str, dst: str, weight: WeightFn, modes: set[str], k: int = 5) -> list[list[Edge]]:
    """Yen's algorithm for loop-free k shortest paths."""
    first = dijkstra(graph, src, dst, weight, modes)
    if not first:
        return []
    found = [first]
    candidates: list[tuple[float, int, list[Edge]]] = []
    counter = 0
    for _ in range(1, k):
        last = found[-1]
        for i in range(len(last)):
            spur_node = last[i].origin
            root = last[:i]
            banned_edges = set()
            for p in found:
                if len(p) > i and [(e.origin, e.dest, e.mode) for e in p[:i]] == [(e.origin, e.dest, e.mode) for e in root]:
                    banned_edges.add((p[i].origin, p[i].dest, p[i].mode))
            banned_nodes = {e.origin for e in root}
            spur = dijkstra(graph, spur_node, dst, weight, modes, banned_edges, banned_nodes)
            if spur:
                total = root + spur
                key = [(e.origin, e.dest, e.mode) for e in total]
                if all(key != [(e.origin, e.dest, e.mode) for e in p] for p in found) and all(
                    key != [(e.origin, e.dest, e.mode) for e in c[2]] for c in candidates
                ):
                    counter += 1
                    heapq.heappush(candidates, (path_cost(total, weight), counter, total))
        if not candidates:
            break
        found.append(heapq.heappop(candidates)[2])
    return found


def edges_to_legs(path: list[Edge], start_iso_hours: float = 0.0) -> list[dict]:
    """Convert edges to leg dicts. Times are filled in by the caller."""
    return [
        {
            "from": e.origin, "to": e.dest, "mode": e.mode, "carrier": e.carrier,
            "distance_km": e.distance_km, "planned_hours": e.transit_hours,
            "cost_per_kg": e.cost_per_kg, "reliability": e.reliability,
        }
        for e in path
    ]
