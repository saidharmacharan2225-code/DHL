"""Mitigation planner: generate, evaluate and apply recovery options for a shipment.

Options are alternative routings from the shipment's current position (Yen's
k-shortest paths, with a penalty on disrupted hubs) plus customs pre-clearance
where documentation is incomplete. Each option is scored by the live risk
model, so the comparison reflects the same conditions the control tower sees.
"""

import copy
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.db.models import AuditLog, ExceptionCase, MitigationAction, Shipment, utcnow
from app.ml.model import predictor
from app.services.risk import live_snapshot, risk_band
from app.services.routing import SERVICE_MODES, edges_to_legs, k_shortest_paths, make_weight
from app.sim.network_data import leg_co2e_kg
from app.sim.world import current_conditions, load_graph, time_legs

CUSTOMS_PRECLEAR_FEE = 85.0


class NotMitigable(Exception):
    pass


@dataclass
class Anchor:
    hub: str
    keep: int  # number of legs that stay as they are
    depart_at: datetime


def anchor_for(sh: Shipment, now: datetime) -> Anchor | None:
    st = sh.sim_state or {}
    if sh.status == "booked":
        return Anchor(sh.origin_code, 0, max(now, sh.planned_departure))
    if sh.status == "in_transit":
        due = datetime.fromisoformat(st["leg_due_at"])
        leg = sh.legs[sh.current_leg]
        # The model must not see the hidden due time, so use the planned end of this leg.
        planned_end = datetime.fromisoformat(st["leg_started_at"]) + timedelta(hours=leg["planned_hours"])
        _ = due
        return Anchor(leg["to"], sh.current_leg + 1, max(now, planned_end) + timedelta(hours=2))
    if sh.status == "at_hub":
        return Anchor(sh.legs[sh.current_leg]["to"], sh.current_leg + 1, max(now, datetime.fromisoformat(st["next_start"])))
    return None


def _leg_metrics(legs: list[dict], weight: float) -> tuple[float, float]:
    cost = sum(leg["cost_per_kg"] * weight for leg in legs)
    co2 = sum(leg_co2e_kg(leg["mode"], leg["distance_km"], weight) for leg in legs)
    return cost, co2


def _evaluate(sh: Shipment, now: datetime, cong: dict, sev: dict, legs: list[dict], docs: bool | None) -> tuple[float, float]:
    snap = live_snapshot(sh, now, cong, sev, legs_override=legs, docs_override=docs)
    p, d = predictor.predict([snap])
    return float(p[0]), snap.remaining_planned_hours + float(d[0])


def generate_options(db: Session, sh: Shipment, now: datetime,
                     weights: tuple[float, float, float] = (0.5, 0.3, 0.2), k: int = 5) -> list[dict]:
    if sh.status not in ("booked", "in_transit", "at_hub", "customs"):
        raise NotMitigable(f"shipment is {sh.status}; nothing left to re-plan")
    if not predictor.ready:
        raise NotMitigable("risk model not loaded")
    cong, sev, _ = current_conditions(db)
    base_cost, base_co2 = _leg_metrics(sh.legs, sh.weight_kg)
    base_p, base_eta = _evaluate(sh, now, cong, sev, sh.legs, None)
    options = [{
        "id": "keep", "kind": "keep", "title": "Keep current plan",
        "description": "No change. Continue monitoring.",
        "route": [f"{leg['from']}>{leg['to']}:{leg['mode']}" for leg in sh.legs],
        "risk": round(base_p, 4), "eta_hours": round(base_eta, 1), "cost_delta_usd": 0.0, "co2e_delta_kg": 0.0,
        "legs": None, "docs_complete": None,
    }]

    anchor = anchor_for(sh, now)
    if anchor and anchor.hub != sh.dest_code:
        graph = load_graph(db)
        penalty = {h: 40.0 * s for h, s in sev.items() if s > 0.05}
        penalty.update({h: penalty.get(h, 0) + 6.0 * c for h, c in cong.items() if c > 0.6})
        modes = SERVICE_MODES["standard"] if sh.service_level != "express" else SERVICE_MODES["express"]
        # Two searches: the service's own cost/time balance, and a time-first search
        # (which can upgrade slower freight to air) so recovery options are not all slow.
        paths = k_shortest_paths(graph, anchor.hub, sh.dest_code, make_weight(sh.service_level, sh.weight_kg, penalty), modes, k=k)
        paths += k_shortest_paths(graph, anchor.hub, sh.dest_code,
                                  make_weight("express", sh.weight_kg, penalty, weights=(1.0, 0.5, 0.0)), SERVICE_MODES["express"], k=3)
        current_tail = [(leg["from"], leg["to"], leg["mode"]) for leg in sh.legs[anchor.keep:]]
        seen = {tuple(current_tail)}
        for idx, path in enumerate(paths):
            key = tuple((e.origin, e.dest, e.mode) for e in path)
            if key in seen:
                continue
            seen.add(key)
            new_tail = time_legs(edges_to_legs(path), anchor.depart_at)
            full = copy.deepcopy(sh.legs[: anchor.keep]) + new_tail
            p, eta = _evaluate(sh, now, cong, sev, full, None)
            cost, co2 = _leg_metrics(full, sh.weight_kg)
            via = " > ".join([anchor.hub] + [e.dest for e in path])
            modes_used = sorted({e.mode for e in path})
            touched = [e.dest for e in path if sev.get(e.dest, 0) > 0.05]
            note = f"Still passes disrupted hub {', '.join(touched)}." if touched else "Clear of active disruptions."
            options.append({
                "id": f"route-{idx}", "kind": "reroute", "title": f"Reroute via {via}",
                "description": f"Re-plan from {anchor.hub} using {', '.join(modes_used)}. {note}",
                "route": [f"{leg['from']}>{leg['to']}:{leg['mode']}" for leg in full],
                "risk": round(p, 4), "eta_hours": round(eta, 1),
                "cost_delta_usd": round(cost - base_cost, 2), "co2e_delta_kg": round(co2 - base_co2, 2),
                "legs": full, "docs_complete": None,
            })

    customs_open = sh.cross_border and not sh.docs_complete and sh.status in ("booked", "in_transit", "at_hub", "customs")
    if customs_open:
        p, eta = _evaluate(sh, now, cong, sev, sh.legs, True)
        options.append({
            "id": "preclear", "kind": "customs_preclear", "title": "Pre-clear customs with complete documents",
            "description": "Request missing commercial documents from the shipper and file the import declaration before arrival.",
            "route": [f"{leg['from']}>{leg['to']}:{leg['mode']}" for leg in sh.legs],
            "risk": round(p, 4), "eta_hours": round(eta, 1), "cost_delta_usd": CUSTOMS_PRECLEAR_FEE, "co2e_delta_kg": 0.0,
            "legs": None, "docs_complete": True,
        })

    keep = options[0]
    # Drop alternatives that are no better than staying put on both risk and ETA.
    options = [keep] + [o for o in options[1:] if o["risk"] < keep["risk"] - 0.02 or o["eta_hours"] < keep["eta_hours"] - 1]
    _rank(options, weights)
    return options


def _rank(options: list[dict], weights: tuple[float, float, float]) -> None:
    """Weighted score on normalized ETA, cost and CO2e, plus Pareto flags. Lower score is better."""
    def norm(key: str) -> dict[str, float]:
        vals = [o[key] for o in options]
        lo, hi = min(vals), max(vals)
        return {o["id"]: 0.0 if hi == lo else (o[key] - lo) / (hi - lo) for o in options}

    w_t, w_c, w_e = weights
    total = (w_t + w_c + w_e) or 1.0
    n_eta, n_cost, n_co2, n_risk = norm("eta_hours"), norm("cost_delta_usd"), norm("co2e_delta_kg"), norm("risk")
    for o in options:
        o["score"] = round((w_t * (0.5 * n_eta[o["id"]] + 0.5 * n_risk[o["id"]]) + w_c * n_cost[o["id"]] + w_e * n_co2[o["id"]]) / total, 4)
        o["pareto"] = not any(
            other is not o and other["risk"] <= o["risk"] and other["cost_delta_usd"] <= o["cost_delta_usd"]
            and other["co2e_delta_kg"] <= o["co2e_delta_kg"]
            and (other["risk"] < o["risk"] or other["cost_delta_usd"] < o["cost_delta_usd"] or other["co2e_delta_kg"] < o["co2e_delta_kg"])
            for other in options
        )
    options.sort(key=lambda o: o["score"])
    if options:
        options[0]["recommended"] = True


def apply_option(db: Session, sh: Shipment, option_id: str, now: datetime, user_id: int,
                 case: ExceptionCase | None, weights: tuple[float, float, float] = (0.5, 0.3, 0.2)) -> dict:
    options = generate_options(db, sh, now, weights)
    chosen = next((o for o in options if o["id"] == option_id), None)
    if chosen is None:
        raise NotMitigable("option is no longer available; refresh the options")
    before = sh.risk_score
    if chosen["kind"] == "reroute":
        sh.legs = chosen["legs"]
        st = copy.deepcopy(sh.sim_state or {})
        gt = st.get("gt")
        keep = anchor_for(sh, now).keep if sh.status != "booked" else 0
        if gt:
            gt["leg_delays"] = gt["leg_delays"][:keep] if sh.status != "in_transit" else gt["leg_delays"][: sh.current_leg + 1]
        if sh.status == "booked":
            sh.planned_departure = datetime.fromisoformat(sh.legs[0]["planned_departure"])
        elif sh.status == "at_hub":
            st["next_start"] = sh.legs[sh.current_leg + 1]["planned_departure"]
        sh.sim_state = st
        sh.cost_usd, sh.co2e_kg = (round(v, 2) for v in _leg_metrics(sh.legs, sh.weight_kg))
        sh.mitigated = True
    elif chosen["kind"] == "customs_preclear":
        sh.docs_complete = True
        sh.cost_usd = round(sh.cost_usd + CUSTOMS_PRECLEAR_FEE, 2)
        sh.mitigated = True
    sh.risk_score = chosen["risk"]
    sh.risk_band = risk_band(chosen["risk"])
    sh.predicted_eta = (now + timedelta(hours=chosen["eta_hours"])).replace(microsecond=0)
    action = MitigationAction(
        shipment_id=sh.id, case_id=case.id if case else None, kind=chosen["kind"],
        option={k: v for k, v in chosen.items() if k != "legs"}, risk_before=before, risk_after=chosen["risk"],
        applied_by=user_id,
    )
    db.add(action)
    if case and case.status in ("open", "acknowledged"):
        case.status = "mitigating"
        case.acknowledged_at = case.acknowledged_at or utcnow()
    db.add(AuditLog(actor_id=user_id, action="shipment.mitigated", entity_type="shipment", entity_id=str(sh.id),
                    detail={"option": chosen["id"], "kind": chosen["kind"], "risk_before": before, "risk_after": chosen["risk"]}))
    db.commit()
    return {k: v for k, v in chosen.items() if k != "legs"} | {"risk_before": before}
