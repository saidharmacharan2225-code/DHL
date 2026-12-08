from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import audit, get_current_user, operator, sim_now
from app.core.events import bus
from app.db.models import Disruption, Hub, Lane, Shipment, User
from app.db.session import get_db
from app.schemas import DisruptionCreate, DisruptionOut, HubOut, LaneOut
from app.services.risk import ACTIVE_STATUSES
from app.sim.world import current_conditions

router = APIRouter(tags=["network"])


@router.get("/network/hubs", response_model=list[HubOut])
def hubs(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, sev, _ = current_conditions(db)
    out = []
    for h in db.scalars(select(Hub).order_by(Hub.code)).all():
        item = HubOut.model_validate(h)
        item.disruption_severity = sev.get(h.code, 0.0)
        out.append(item)
    return out


@router.get("/network/lanes", response_model=list[LaneOut])
def lanes(mode: str | None = None, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Lane).order_by(Lane.origin_code, Lane.dest_code)
    if mode:
        stmt = stmt.where(Lane.mode == mode)
    return db.scalars(stmt).all()


def _affected(db: Session, touching: dict[str, list[int]], d: Disruption, live: list[Shipment]) -> DisruptionOut:
    out = DisruptionOut.model_validate(d)
    hubs = sorted(h for h, ids in touching.items() if d.id in ids)
    out.affected_hubs = hubs
    hubset = set(hubs)
    out.affected_shipments = sum(
        1 for s in live if hubset & {x for leg in s.legs[s.current_leg:] for x in (leg["from"], leg["to"])}
    ) if d.active else 0
    return out


@router.get("/disruptions", response_model=list[DisruptionOut])
def list_disruptions(active: bool | None = True, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Disruption).order_by(Disruption.starts_at.desc())
    if active is not None:
        stmt = stmt.where(Disruption.active.is_(active))
    rows = db.scalars(stmt.limit(200)).all()
    _, _, touching = current_conditions(db)
    live = db.scalars(select(Shipment).where(Shipment.is_historical.is_(False), Shipment.status.in_(ACTIVE_STATUSES))).all()
    return [_affected(db, touching, d, live) for d in rows]


@router.post("/disruptions", response_model=DisruptionOut, status_code=201)
def create_disruption(body: DisruptionCreate, request: Request, user: User = Depends(operator), db: Session = Depends(get_db)):
    hub = db.get(Hub, body.hub_code.upper())
    if not hub:
        raise HTTPException(422, "Unknown hub code")
    now = sim_now(db)
    d = Disruption(kind=body.kind, title=body.title, description=body.description, hub_code=hub.code,
                   lat=hub.lat, lon=hub.lon, radius_km=body.radius_km, severity=body.severity, starts_at=now,
                   ends_at=now + timedelta(hours=body.duration_hours), active=True, source="manual", created_by=user.id)
    db.add(d)
    db.flush()
    audit(db, request, user, "disruption.created", "disruption", d.id, title=d.title, hub=hub.code, severity=d.severity)
    db.commit()
    bus.publish("disruption.started", {"id": d.id, "title": d.title, "kind": d.kind, "hub": hub.code, "severity": d.severity})
    _, _, touching = current_conditions(db)
    live = db.scalars(select(Shipment).where(Shipment.is_historical.is_(False), Shipment.status.in_(ACTIVE_STATUSES))).all()
    return _affected(db, touching, d, live)


@router.post("/disruptions/{disruption_id}/end", response_model=DisruptionOut)
def end_disruption(disruption_id: int, request: Request, user: User = Depends(operator), db: Session = Depends(get_db)):
    d = db.get(Disruption, disruption_id)
    if not d:
        raise HTTPException(404, "Disruption not found")
    if not d.active:
        raise HTTPException(409, "Disruption already ended")
    d.active = False
    d.ends_at = sim_now(db)
    audit(db, request, user, "disruption.ended", "disruption", d.id)
    db.commit()
    bus.publish("disruption.ended", {"id": d.id, "title": d.title, "hub": d.hub_code})
    return DisruptionOut.model_validate(d)
