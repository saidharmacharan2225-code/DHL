import random
from datetime import datetime

from app.services.routing import (
    CONNECTION_BUFFER_HOURS,
    CUSTOMS_PLANNED_HOURS,
    DELIVERY_HOURS,
    SERVICE_MODES,
    Graph,
    dijkstra,
    k_shortest_paths,
    make_weight,
    remaining_plan_hours,
)
from app.sim.groundtruth import sample_customs_extra, sample_leg_delay
from app.sim.network_data import HUBS, build_lanes, haversine_km, leg_co2e_kg

GRAPH = Graph.from_lanes(build_lanes())


def test_haversine_known_distance():
    # Frankfurt to New York JFK is roughly 6,200 km great-circle.
    d = haversine_km(50.033, 8.570, 40.641, -73.778)
    assert 6100 < d < 6300


def test_every_hub_is_reachable_from_every_other():
    codes = [h[0] for h in HUBS]
    w = make_weight("standard", 100)
    for a in codes:
        for b in codes:
            if a != b:
                assert dijkstra(GRAPH, a, b, w, SERVICE_MODES["standard"]), f"{a}->{b} unreachable"


def test_express_routes_use_only_air_and_road():
    path = dijkstra(GRAPH, "CNSHA", "JFK", make_weight("express", 20), SERVICE_MODES["express"])
    assert path and {e.mode for e in path} <= {"air", "road"}
    assert path[0].origin == "CNSHA" and path[-1].dest == "JFK"


def test_economy_prefers_cheaper_modes_than_express():
    w_kg = 5000
    exp = dijkstra(GRAPH, "CNSHA", "NLRTM", make_weight("express", w_kg), SERVICE_MODES["express"])
    eco = dijkstra(GRAPH, "CNSHA", "NLRTM", make_weight("economy", w_kg), SERVICE_MODES["economy"])
    cost = lambda p: sum(e.cost_per_kg for e in p)  # noqa: E731
    hours = lambda p: sum(e.transit_hours for e in p)  # noqa: E731
    assert cost(eco) < cost(exp)
    assert hours(exp) < hours(eco)


def test_k_shortest_paths_are_distinct_and_ordered():
    w = make_weight("standard", 100)
    paths = k_shortest_paths(GRAPH, "LEJ", "SYD", w, SERVICE_MODES["standard"], k=5)
    assert len(paths) >= 3
    keys = [tuple((e.origin, e.dest, e.mode) for e in p) for p in paths]
    assert len(set(keys)) == len(keys)
    costs = [sum(w(e) for e in p) for p in paths]
    assert costs == sorted(costs)
    for p in paths:  # loop free
        nodes = [p[0].origin] + [e.dest for e in p]
        assert len(nodes) == len(set(nodes))


def test_hub_penalty_steers_route_away():
    w = make_weight("express", 50)
    base = dijkstra(GRAPH, "MAD", "SIN", w, SERVICE_MODES["express"])
    via = {e.dest for e in base[:-1]}
    blocked = next(iter(via))
    avoid = dijkstra(GRAPH, "MAD", "SIN", make_weight("express", 50, {blocked: 1000}), SERVICE_MODES["express"])
    assert blocked not in {e.dest for e in avoid}


def test_remaining_plan_hours_components():
    legs = [{"planned_hours": 10.0}, {"planned_hours": 5.0}]
    assert remaining_plan_hours(legs, None, True) == 15 + CONNECTION_BUFFER_HOURS + CUSTOMS_PLANNED_HOURS + DELIVERY_HOURS
    assert remaining_plan_hours(legs, 3.0, False) == 8 + CONNECTION_BUFFER_HOURS + DELIVERY_HOURS
    assert remaining_plan_hours([], None, True) == CUSTOMS_PLANNED_HOURS + DELIVERY_HOURS


def test_emissions_ordering_by_mode():
    per = {m: leg_co2e_kg(m, 1000, 1000) for m in ("air", "road", "rail", "ocean")}
    assert per["air"] > per["road"] > per["rail"] > per["ocean"]
    assert per["air"] == 602.0  # 1 t over 1,000 km at 602 g/tkm


def test_ground_truth_reacts_to_disruption_and_documents():
    rng = random.Random(0)
    calm = sum(sample_leg_delay(rng, "air", 0.2, 0.2, 0.0, 0.93, False)[0] for _ in range(3000))
    storm = sum(sample_leg_delay(rng, "air", 0.2, 0.2, 0.9, 0.93, False)[0] for _ in range(3000))
    assert storm > calm * 3
    docs_ok = sum(sample_customs_extra(rng, True, "apparel", 0, 0.3) for _ in range(3000))
    docs_bad = sum(sample_customs_extra(rng, False, "apparel", 0, 0.3) for _ in range(3000))
    assert docs_bad > docs_ok * 4


def test_draft_shipment_is_consistent():
    from app.sim.world import draft_shipment

    class H:
        def __init__(self, country):
            self.country = country

    hubs = {h[0]: H(h[3]) for h in HUBS}
    rng = random.Random(3)
    for _ in range(50):
        d = draft_shipment(rng, GRAPH, hubs, datetime(2026, 3, 1), datetime(2026, 3, 1))
        assert d["legs"][0]["from"] == d["origin_code"] and d["legs"][-1]["to"] == d["dest_code"]
        for a, b in zip(d["legs"], d["legs"][1:]):
            assert a["to"] == b["from"]
        assert d["promised_eta"] > d["planned_departure"]
        assert d["co2e_kg"] > 0 and d["cost_usd"] > 0
