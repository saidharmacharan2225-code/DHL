"""Synthetic world: network seeding, shipment planning, conditions and history.

Everything generated here is SIMULATED and labelled as such in the API and UI.
"""

import random
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Disruption, Hub, Lane, Shipment, SystemState
from app.ml.features import COMMODITIES
from app.services.routing import (
    SERVICE_MODES,
    Graph,
    dijkstra,
    edges_to_legs,
    make_weight,
    remaining_plan_hours,
)
from app.sim.groundtruth import is_peak, sample_customs_extra, sample_leg_delay
from app.sim.network_data import HUBS, build_lanes, haversine_km, leg_co2e_kg

CUSTOMERS = [
    "Northwind Components", "Halvorsen Medical", "Blue Fjord Apparel", "Kestrel Automotive",
    "Lumen Devices", "Orchard Fresh Exports", "Sable Industrial", "Tidewater Pharma",
    "Granite Machine Works", "Vireo Consumer Tech", "Cobalt Mobility", "Aurora Biologics",
    "Pinecrest Textiles", "Meridian Instruments", "Quarry Line Tools", "Solstice Retail Group",
]

COMMODITY_PROFILE = {
    # weight lognormal mu, sigma ; value per kg range
    "electronics": (3.5, 1.0, (60, 400)),
    "pharma": (3.0, 1.0, (150, 900)),
    "automotive": (5.0, 1.1, (15, 80)),
    "apparel": (4.5, 1.0, (10, 45)),
    "perishables": (5.5, 0.8, (4, 20)),
    "industrial": (6.0, 1.0, (5, 40)),
    "documents": (0.5, 0.6, (20, 200)),
}
SERVICE_SHARE = [("express", 0.45), ("standard", 0.35), ("economy", 0.20)]
BUFFER_RANGE = {"express": (1.0, 4.0), "standard": (2.0, 12.0), "economy": (4.0, 24.0)}


def _sim_now_default() -> datetime:
    return datetime.utcnow().replace(second=0, microsecond=0)


def get_sim_clock(db: Session) -> tuple[datetime, int]:
    row = db.get(SystemState, "sim_clock")
    if row is None:
        now = _sim_now_default()
        db.add(SystemState(key="sim_clock", value={"now": now.isoformat(), "tick": 0}))
        db.flush()
        return now, 0
    return datetime.fromisoformat(row.value["now"]), int(row.value["tick"])


def set_sim_clock(db: Session, now: datetime, tick: int) -> None:
    row = db.get(SystemState, "sim_clock")
    if row is None:
        db.add(SystemState(key="sim_clock", value={"now": now.isoformat(), "tick": tick}))
    else:
        row.value = {"now": now.isoformat(), "tick": tick}


def ensure_network(db: Session, rng: random.Random) -> None:
    if db.scalar(select(func.count()).select_from(Hub)):
        return
    for code, name, city, country, region, kind, lat, lon in HUBS:
        db.add(Hub(code=code, name=name, city=city, country=country, region=region, kind=kind,
                   lat=lat, lon=lon, congestion=round(rng.uniform(0.15, 0.45), 3)))
    db.flush()
    for ln in build_lanes():
        db.add(Lane(**ln))
    db.flush()


_graph_cache: Graph | None = None


def load_graph(db: Session) -> Graph:
    global _graph_cache
    if _graph_cache is None:
        lanes = db.scalars(select(Lane)).all()
        _graph_cache = Graph.from_lanes(
            {"origin_code": ln.origin_code, "dest_code": ln.dest_code, "mode": ln.mode,
             "distance_km": ln.distance_km, "transit_hours": ln.transit_hours,
             "cost_per_kg": ln.cost_per_kg, "carrier": ln.carrier, "reliability": ln.reliability}
            for ln in lanes
        )
    return _graph_cache


def reset_graph_cache() -> None:
    global _graph_cache
    _graph_cache = None


def current_conditions(db: Session) -> tuple[dict[str, float], dict[str, float], dict[str, list[int]]]:
    """Hub congestion, disruption severity per hub, and which disruptions touch each hub."""
    hubs = db.scalars(select(Hub)).all()
    cong = {h.code: h.congestion for h in hubs}
    sev = {h.code: 0.0 for h in hubs}
    touching: dict[str, list[int]] = {}
    for d in db.scalars(select(Disruption).where(Disruption.active.is_(True))).all():
        for h in hubs:
            if d.kind == "customs_outage":
                center = db.get(Hub, d.hub_code)
                s = d.severity if center and h.country == center.country else 0.0
            else:
                dist = haversine_km(d.lat, d.lon, h.lat, h.lon)
                s = d.severity * max(0.0, 1 - dist / d.radius_km) ** 0.5 if dist < d.radius_km else 0.0
            if s > 0.01:
                sev[h.code] = max(sev[h.code], round(s, 3))
                touching.setdefault(h.code, []).append(d.id)
    return cong, sev, touching


def _pick_service(rng: random.Random) -> str:
    r, acc = rng.random(), 0.0
    for name, share in SERVICE_SHARE:
        acc += share
        if r <= acc:
            return name
    return "standard"


def plan_route(graph: Graph, origin: str, dest: str, service: str, weight_kg: float) -> list[dict] | None:
    path = dijkstra(graph, origin, dest, make_weight(service, weight_kg), SERVICE_MODES[service])
    return edges_to_legs(path) if path else None


def time_legs(legs: list[dict], start: datetime) -> list[dict]:
    from app.services.routing import CONNECTION_BUFFER_HOURS

    t = start
    out = []
    for leg in legs:
        leg = dict(leg)
        leg["planned_departure"] = t.isoformat()
        arr = t + timedelta(hours=leg["planned_hours"])
        leg["planned_arrival"] = arr.isoformat()
        out.append(leg)
        t = arr + timedelta(hours=CONNECTION_BUFFER_HOURS)
    return out


def draft_shipment(rng: random.Random, graph: Graph, hubs: dict[str, Hub], departure: datetime,
                   created_at: datetime) -> dict:
    codes = list(hubs)
    for _ in range(50):
        origin, dest = rng.sample(codes, 2)
        service = _pick_service(rng)
        commodity = rng.choices(COMMODITIES, weights=[22, 12, 14, 16, 8, 18, 10])[0]
        mu, sigma, vrange = COMMODITY_PROFILE[commodity]
        if service == "economy":
            mu += 1.5
        weight = round(min(max(rng.lognormvariate(mu, sigma), 0.3), 24000), 1)
        legs = plan_route(graph, origin, dest, service, weight)
        if legs is None and service != "standard":
            service = "standard"
            legs = plan_route(graph, origin, dest, service, weight)
        if legs:
            break
    else:  # pragma: no cover - the network is connected
        raise RuntimeError("could not plan a shipment")
    value = round(weight * rng.uniform(*vrange), 2)
    cross_border = hubs[origin].country != hubs[dest].country
    docs_complete = rng.random() > (0.12 if cross_border else 0.0)
    buffer_h = round(rng.uniform(*BUFFER_RANGE[service]), 2)
    timed = time_legs(legs, departure)
    promised = departure + timedelta(hours=remaining_plan_hours(legs, None, cross_border) + buffer_h)
    cost = sum(leg["cost_per_kg"] * weight for leg in legs)
    co2 = sum(leg_co2e_kg(leg["mode"], leg["distance_km"], weight) for leg in legs)
    return {
        "tracking_no": "SN" + "".join(str(rng.randint(0, 9)) for _ in range(10)),
        "customer": rng.choice(CUSTOMERS),
        "origin_code": origin, "dest_code": dest, "service_level": service, "commodity": commodity,
        "weight_kg": weight, "value_usd": value, "cross_border": cross_border, "docs_complete": docs_complete,
        "legs": timed, "planned_departure": departure, "promised_eta": promised, "predicted_eta": promised,
        "cost_usd": round(cost, 2), "co2e_kg": round(co2, 2), "created_at": created_at,
        "buffer_h": buffer_h,
    }


def _shift_times(d: dict, delta: timedelta) -> None:
    for key in ("planned_departure", "promised_eta", "predicted_eta", "created_at"):
        d[key] = d[key] - delta
    for leg in d["legs"]:
        for key in ("planned_departure", "planned_arrival"):
            leg[key] = (datetime.fromisoformat(leg[key]) - delta).isoformat()


def generate_history(db: Session, n: int, rng: random.Random, sim_now: datetime, days: int = 120) -> int:
    """Create n delivered historical shipments with ground-truth outcomes."""
    from app.sim.groundtruth import GRACE_HOURS

    graph = load_graph(db)
    hubs = {h.code: h for h in db.scalars(select(Hub)).all()}
    batch = []
    for _i in range(n):
        dep = sim_now - timedelta(days=days) + timedelta(minutes=rng.uniform(0, (days - 12) * 24 * 60))
        d = draft_shipment(rng, graph, hubs, dep, dep - timedelta(hours=rng.uniform(2, 48)))
        peak = is_peak(dep.month)
        route_hubs = list(dict.fromkeys([x for leg in d["legs"] for x in (leg["from"], leg["to"])]))
        cond = {}
        for h in route_hubs:
            c = rng.betavariate(2.2 + 1.2 * peak, 4.0)
            s = rng.uniform(0.3, 0.95) if rng.random() < 0.07 else 0.0
            cond[h] = [round(c, 3), round(s, 3)]
        delays, causes = [], []
        for leg in d["legs"]:
            cf, ct = cond[leg["from"]], cond[leg["to"]]
            dl, cause = sample_leg_delay(rng, leg["mode"], cf[0], ct[0], max(cf[1], ct[1]), leg["reliability"], peak)
            delays.append(dl)
            causes.append(cause)
        customs_extra = 0.0
        if d["cross_border"]:
            dc = cond[d["dest_code"]]
            customs_extra = sample_customs_extra(rng, d["docs_complete"], d["commodity"], dc[1], dc[0])
        total = sum(delays) + customs_extra
        delay_vs_promise = round(total - d["buffer_h"], 2)
        cause = None
        if delay_vs_promise > GRACE_HOURS[d["service_level"]]:
            biggest = max(range(len(delays)), key=lambda j: delays[j])
            cause = "customs" if customs_extra > delays[biggest] else (causes[biggest] or "capacity")
        arrival = d["promised_eta"] + timedelta(hours=delay_vs_promise)
        latest = sim_now - timedelta(hours=1)
        if arrival > latest:  # history must be fully in the past: shift the whole record back
            shift = arrival - latest + timedelta(hours=rng.uniform(1, 96))
            _shift_times(d, shift)
            arrival -= shift
        buffer_h = d.pop("buffer_h")
        batch.append(Shipment(
            **d, status="delivered", current_leg=len(d["legs"]) - 1, actual_arrival=arrival,
            delay_hours=delay_vs_promise, delay_cause=cause, risk_score=0.0, risk_band="low", risk_factors=[],
            is_historical=True,
            sim_state={"gt": {"leg_delays": delays, "customs_extra": customs_extra, "buffer_h": buffer_h, "cond": cond}},
        ))
        if len(batch) >= 1000:
            db.add_all(batch)
            db.flush()
            batch = []
    db.add_all(batch)
    db.flush()
    return n


def training_records(db: Session) -> list[dict]:
    """Delivered shipments with ground truth, excluding manually rerouted ones."""
    rows = db.execute(
        select(Shipment.service_level, Shipment.commodity, Shipment.weight_kg, Shipment.value_usd,
               Shipment.cross_border, Shipment.docs_complete, Shipment.legs, Shipment.dest_code,
               Shipment.planned_departure, Shipment.sim_state)
        .where(Shipment.status == "delivered", Shipment.mitigated.is_(False))
    ).all()
    out = []
    for r in rows:
        gt = (r.sim_state or {}).get("gt")
        if not gt or len(gt.get("leg_delays", [])) != len(r.legs):
            continue
        out.append({
            "service_level": r.service_level, "commodity": r.commodity, "weight_kg": r.weight_kg,
            "value_usd": r.value_usd, "cross_border": r.cross_border, "docs_complete": r.docs_complete,
            "legs": r.legs, "dest_code": r.dest_code, "month": r.planned_departure.month, "gt": gt,
        })
    return out
