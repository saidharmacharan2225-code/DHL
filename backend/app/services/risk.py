"""Live risk scoring, exception opening and notification fan-out."""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.metrics import metrics
from app.db.models import AuditLog, ExceptionCase, Notification, Shipment, User, utcnow
from app.ml.features import GROUP_LABELS, Snapshot
from app.ml.model import predictor
from app.services.routing import CUSTOMS_PLANNED_HOURS, DELIVERY_HOURS, remaining_plan_hours
from app.sim.groundtruth import is_peak

ACTIVE_STATUSES = ("booked", "in_transit", "at_hub", "customs", "out_for_delivery")
OPEN_CASE_STATUSES = ("open", "acknowledged", "mitigating")
CAUSE_FROM_FACTOR = {
    "congestion": "congestion", "disruption": "disruption", "customs": "customs",
    "schedule_slip": "schedule_slip", "carrier": "carrier", "peak_season": "capacity",
    "route": "capacity", "cargo": "capacity",
}
# Response SLAs measure people, so they run on the wall clock, not the simulation clock.
SLA_HOURS = {"critical": 0.5, "high": 2, "medium": 8, "low": 24}


def risk_band(p: float) -> str:
    if p >= 0.8:
        return "critical"
    if p >= 0.6:
        return "high"
    if p >= 0.3:
        return "medium"
    return "low"


def _hours(td: timedelta) -> float:
    return td.total_seconds() / 3600.0


def live_snapshot(sh: Shipment, now: datetime, cong: dict[str, float], sev: dict[str, float],
                  legs_override: list[dict] | None = None, docs_override: bool | None = None) -> Snapshot:
    """Describe a live shipment as the model sees it. Never reads hidden ground truth."""
    st = sh.sim_state or {}
    legs = legs_override if legs_override is not None else sh.legs
    docs = sh.docs_complete if docs_override is None else docs_override
    status = sh.status
    customs_pending = sh.cross_border and status in ("booked", "in_transit", "at_hub", "customs")
    if status == "booked":
        wait = max(0.0, _hours(sh.planned_departure - now))
        ahead = legs
        remaining = wait + remaining_plan_hours(ahead, None, customs_pending)
    elif status in ("in_transit", "at_hub"):
        i = sh.current_leg
        ahead = legs[i:]
        if status == "in_transit" and st.get("leg_started_at"):
            elapsed = _hours(now - datetime.fromisoformat(st["leg_started_at"]))
            remaining = remaining_plan_hours(ahead, ahead[0]["planned_hours"] - elapsed, customs_pending)
        else:
            nxt = st.get("next_start")
            wait = max(0.0, _hours(datetime.fromisoformat(nxt) - now)) if nxt else 0.0
            ahead = legs[i + 1:] if status == "at_hub" else ahead
            remaining = wait + remaining_plan_hours(ahead, None, customs_pending)
    elif status == "customs":
        ahead = []
        started = datetime.fromisoformat(st.get("stage_started_at", now.isoformat()))
        remaining = max(0.0, CUSTOMS_PLANNED_HOURS - _hours(now - started)) + DELIVERY_HOURS
    else:  # out_for_delivery or later
        ahead = []
        customs_pending = False
        started = datetime.fromisoformat(st.get("stage_started_at", now.isoformat()))
        remaining = max(0.0, DELIVERY_HOURS - _hours(now - started))
    slack = _hours(sh.promised_eta - now) - remaining
    return Snapshot(
        service_level=sh.service_level, commodity=sh.commodity, weight_kg=sh.weight_kg,
        value_usd=sh.value_usd, cross_border=sh.cross_border, docs_complete=docs,
        customs_pending=customs_pending, n_legs_total=len(legs), remaining_legs=ahead,
        remaining_planned_hours=remaining, total_distance_km=sum(leg["distance_km"] for leg in legs),
        schedule_slack_hours=slack, hub_congestion=cong, hub_severity=sev, dest_code=sh.dest_code,
        peak=is_peak(now.month),
    )


def score_shipments(db: Session, shipments: list[Shipment], now: datetime, cong: dict, sev: dict) -> list[Shipment]:
    """Rescore shipments in one batch. Returns shipments whose band changed upward."""
    if not shipments or not predictor.ready:
        return []
    snaps = [live_snapshot(s, now, cong, sev) for s in shipments]
    probs, extra = predictor.predict(snaps)
    metrics.inc("model_predictions_total", len(snaps))
    escalated = []
    explain_idx = [i for i, p in enumerate(probs) if p >= 0.3]
    explanations = dict(zip(explain_idx, predictor.explain_batch([snaps[i] for i in explain_idx])))
    for i, (sh, snap, p, d) in enumerate(zip(shipments, snaps, probs, extra)):
        p = float(p)
        old_band = sh.risk_band
        sh.risk_score = round(p, 4)
        sh.risk_band = risk_band(p)
        sh.predicted_eta = (now + timedelta(hours=snap.remaining_planned_hours + float(d))).replace(microsecond=0)
        sh.last_scored_at = now
        sh.risk_factors = explanations.get(i, [])
        if ["low", "medium", "high", "critical"].index(sh.risk_band) > ["low", "medium", "high", "critical"].index(old_band):
            escalated.append(sh)
    return escalated


def case_severity(sh: Shipment) -> str:
    p = sh.risk_score
    if p >= 0.85 or (p >= 0.7 and (sh.service_level == "express" or sh.value_usd > 50_000)):
        return "critical"
    if p >= 0.7:
        return "high"
    return "medium"


def notify_ops(db: Session, level: str, title: str, body: str, link: str | None) -> int:
    users = db.scalars(select(User).where(User.is_active.is_(True), User.role.in_(("admin", "controller")))).all()
    for u in users:
        db.add(Notification(user_id=u.id, level=level, title=title, body=body, link=link))
    return len(users)


def open_cases_for_risky(db: Session, shipments: list[Shipment], now: datetime) -> list[ExceptionCase]:
    threshold = get_settings().risk_threshold
    risky = [s for s in shipments if s.risk_score >= threshold and s.status in ACTIVE_STATUSES]
    if not risky:
        return []
    ids = [s.id for s in risky]
    existing = set(db.scalars(
        select(ExceptionCase.shipment_id).where(
            ExceptionCase.shipment_id.in_(ids), ExceptionCase.status.in_(OPEN_CASE_STATUSES))
    ).all())
    opened = []
    wall = utcnow()
    for sh in risky:
        if sh.id in existing:
            continue
        top = sh.risk_factors[0]["factor"] if sh.risk_factors else "capacity"
        cause = CAUSE_FROM_FACTOR.get(top, "capacity")
        sev = case_severity(sh)
        label = GROUP_LABELS.get(top, "Elevated delay risk")
        case = ExceptionCase(
            shipment_id=sh.id, status="open", severity=sev, root_cause=cause,
            risk_score_at_open=sh.risk_score,
            summary=f"{sh.tracking_no} {sh.origin_code}->{sh.dest_code}: {sh.risk_score:.0%} late risk. Main driver: {label.lower()}",
            opened_at=wall, sla_due_at=wall + timedelta(hours=SLA_HOURS[sev]),
        )
        db.add(case)
        db.flush()
        db.add(AuditLog(actor_id=None, action="case.opened", entity_type="exception_case", entity_id=str(case.id),
                        detail={"shipment": sh.tracking_no, "risk": sh.risk_score, "cause": cause, "auto": True}))
        if sev in ("high", "critical"):
            notify_ops(db, "critical" if sev == "critical" else "warning",
                       f"{sev.title()} exception: {sh.tracking_no}", case.summary, f"/exceptions/{case.id}")
        metrics.inc("exceptions_opened_total", severity=sev)
        opened.append(case)
    return opened
