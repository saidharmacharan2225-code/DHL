"""Operational analytics computed from the database on every request."""

from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, sim_now
from app.core.config import get_settings
from app.db.models import ExceptionCase, MitigationAction, Shipment, User, utcnow
from app.db.session import get_db
from app.services.risk import ACTIVE_STATUSES, OPEN_CASE_STATUSES
from app.sim.groundtruth import GRACE_HOURS

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _late_expr():
    return case(
        *[(Shipment.service_level == s, Shipment.delay_hours > g) for s, g in GRACE_HOURS.items()], else_=False
    )


@router.get("/overview")
def overview(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = sim_now(db)
    threshold = get_settings().risk_threshold
    live = select(Shipment).where(Shipment.is_historical.is_(False), Shipment.status.in_(ACTIVE_STATUSES)).subquery()
    active = db.scalar(select(func.count()).select_from(live)) or 0
    at_risk = db.scalar(select(func.count()).select_from(live).where(live.c.risk_score >= threshold)) or 0
    value_at_risk = db.scalar(select(func.coalesce(func.sum(live.c.value_usd), 0)).where(live.c.risk_score >= threshold)) or 0
    open_cases = db.scalar(select(func.count()).select_from(ExceptionCase).where(ExceptionCase.status.in_(OPEN_CASE_STATUSES))) or 0
    breached = db.scalar(select(func.count()).select_from(ExceptionCase).where(
        ExceptionCase.status.in_(OPEN_CASE_STATUSES), ExceptionCase.sla_due_at < utcnow(), ExceptionCase.acknowledged_at.is_(None))) or 0
    since = now - timedelta(days=30)
    delivered = select(Shipment).where(Shipment.status == "delivered", Shipment.actual_arrival >= since)
    n_del = db.scalar(select(func.count()).select_from(delivered.subquery())) or 0
    n_late = db.scalar(select(func.count()).select_from(delivered.where(_late_expr()).subquery())) or 0
    co2 = db.scalar(select(func.coalesce(func.sum(Shipment.co2e_kg), 0)).where(Shipment.status == "delivered", Shipment.actual_arrival >= since)) or 0
    mitigations = db.scalar(select(func.count()).select_from(MitigationAction)) or 0
    avoided = db.scalar(select(func.coalesce(func.sum(MitigationAction.risk_before - MitigationAction.risk_after), 0))) or 0
    by_status = dict(db.execute(select(live.c.status, func.count()).group_by(live.c.status)).all())
    by_band = dict(db.execute(select(live.c.risk_band, func.count()).group_by(live.c.risk_band)).all())
    return {
        "sim_now": now, "active_shipments": active, "at_risk": at_risk, "value_at_risk_usd": round(float(value_at_risk), 2),
        "open_exceptions": open_cases, "sla_breached": breached,
        "on_time_rate_30d": round(1 - n_late / n_del, 4) if n_del else None, "delivered_30d": n_del,
        "co2e_tonnes_30d": round(float(co2) / 1000, 2), "co2e_kg_per_shipment_30d": round(float(co2) / n_del, 2) if n_del else None,
        "mitigations_applied": mitigations, "expected_late_shipments_avoided": round(float(avoided), 2),
        "by_status": by_status, "by_risk_band": by_band, "risk_threshold": threshold, "data_label": "SIMULATED",
    }


@router.get("/trends")
def trends(days: int = Query(default=60, ge=7, le=180), _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = sim_now(db)
    since = now - timedelta(days=days)
    day = func.date(Shipment.actual_arrival)
    rows = db.execute(
        select(day, func.count(), func.sum(case((_late_expr(), 1), else_=0)), func.avg(Shipment.delay_hours), func.sum(Shipment.co2e_kg))
        .where(Shipment.status == "delivered", Shipment.actual_arrival >= since).group_by(day).order_by(day)
    ).all()
    return [{"date": str(d), "delivered": n, "late": int(late or 0), "on_time_rate": round(1 - (late or 0) / n, 4) if n else None,
             "avg_delay_hours": round(float(avg or 0), 2), "co2e_kg": round(float(co2 or 0), 1)} for d, n, late, avg, co2 in rows]


@router.get("/delay-causes")
def delay_causes(days: int = Query(default=90, ge=7, le=365), _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    since = sim_now(db) - timedelta(days=days)
    rows = db.execute(select(Shipment.delay_cause, func.count(), func.avg(Shipment.delay_hours))
                      .where(Shipment.status == "delivered", Shipment.delay_cause.is_not(None), Shipment.actual_arrival >= since)
                      .group_by(Shipment.delay_cause).order_by(func.count().desc())).all()
    cases = db.execute(select(ExceptionCase.root_cause, func.count()).group_by(ExceptionCase.root_cause)).all()
    return {"delivered_late": [{"cause": c, "count": n, "avg_delay_hours": round(float(a), 1)} for c, n, a in rows],
            "exception_cases": [{"cause": c, "count": n} for c, n in cases]}


@router.get("/lanes")
def lane_performance(limit: int = Query(default=15, ge=1, le=100), min_volume: int = Query(default=20, ge=1),
                     _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Shipment.origin_code, Shipment.dest_code, func.count(), func.sum(case((_late_expr(), 1), else_=0)),
               func.avg(Shipment.delay_hours), func.avg(Shipment.co2e_kg))
        .where(Shipment.status == "delivered").group_by(Shipment.origin_code, Shipment.dest_code)
        .having(func.count() >= min_volume)
    ).all()
    data = [{"lane": f"{o} > {d}", "origin": o, "dest": d, "shipments": n, "late_rate": round((late or 0) / n, 4),
             "avg_delay_hours": round(float(avg or 0), 2), "avg_co2e_kg": round(float(co2 or 0), 1)} for o, d, n, late, avg, co2 in rows]
    data.sort(key=lambda r: -r["late_rate"])
    return data[:limit]


@router.get("/emissions")
def emissions(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """CO2e by primary transport mode (mode carrying the most distance on each delivered shipment)."""
    totals: dict[str, dict] = defaultdict(lambda: {"shipments": 0, "co2e_kg": 0.0, "tonne_km": 0.0})
    for legs, weight, co2 in db.execute(select(Shipment.legs, Shipment.weight_kg, Shipment.co2e_kg).where(Shipment.status == "delivered")).all():
        dist: dict[str, float] = defaultdict(float)
        for leg in legs:
            dist[leg["mode"]] += leg["distance_km"]
        mode = max(dist, key=dist.get)
        t = totals[mode]
        t["shipments"] += 1
        t["co2e_kg"] += co2
        t["tonne_km"] += weight / 1000 * sum(dist.values())
    return [{"mode": m, "shipments": v["shipments"], "co2e_tonnes": round(v["co2e_kg"] / 1000, 2),
             "g_per_tkm": round(v["co2e_kg"] * 1000 / v["tonne_km"], 1) if v["tonne_km"] else None} for m, v in sorted(totals.items())]


@router.get("/risk-distribution")
def risk_distribution(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    scores = db.scalars(select(Shipment.risk_score).where(Shipment.is_historical.is_(False), Shipment.status.in_(ACTIVE_STATUSES))).all()
    buckets = [0] * 10
    for s in scores:
        buckets[min(int(s * 10), 9)] += 1
    return [{"bucket": f"{i * 10}-{i * 10 + 10}%", "count": c} for i, c in enumerate(buckets)]


@router.get("/service-levels")
def service_levels(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Shipment.service_level, func.count(), func.sum(case((_late_expr(), 1), else_=0)), func.avg(Shipment.cost_usd))
                      .where(Shipment.status == "delivered").group_by(Shipment.service_level)).all()
    return [{"service_level": s, "shipments": n, "on_time_rate": round(1 - (late or 0) / n, 4), "avg_cost_usd": round(float(c or 0), 2)} for s, n, late, c in rows]
