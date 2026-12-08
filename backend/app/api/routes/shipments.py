from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, operator, sim_now
from app.db.models import ExceptionCase, MitigationAction, Shipment, User
from app.db.session import get_db
from app.schemas import ApplyMitigation, MitigationRequest, Page, ShipmentDetail, ShipmentListItem
from app.services.mitigation import NotMitigable, apply_option, generate_options
from app.services.risk import ACTIVE_STATUSES, OPEN_CASE_STATUSES

router = APIRouter(prefix="/shipments", tags=["shipments"])

SORTABLE = {
    "risk": Shipment.risk_score, "eta": Shipment.promised_eta, "created": Shipment.created_at,
    "value": Shipment.value_usd, "tracking": Shipment.tracking_no, "delay": Shipment.delay_hours,
}


@router.get("", response_model=Page[ShipmentListItem])
def list_shipments(
    q: str | None = Query(default=None, max_length=60),
    scope: Literal["live", "history", "all"] = "live",
    status: str | None = None,
    risk_band: str | None = None,
    service_level: str | None = None,
    origin: str | None = None,
    dest: str | None = None,
    customer: str | None = None,
    sort: str = "risk",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Shipment)
    if scope == "live":
        stmt = stmt.where(Shipment.is_historical.is_(False))
    elif scope == "history":
        stmt = stmt.where(Shipment.is_historical.is_(True))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Shipment.tracking_no.ilike(like), Shipment.customer.ilike(like)))
    if status == "active":
        stmt = stmt.where(Shipment.status.in_(ACTIVE_STATUSES))
    elif status:
        stmt = stmt.where(Shipment.status.in_(status.split(",")))
    if risk_band:
        stmt = stmt.where(Shipment.risk_band.in_(risk_band.split(",")))
    if service_level:
        stmt = stmt.where(Shipment.service_level == service_level)
    if origin:
        stmt = stmt.where(Shipment.origin_code == origin.upper())
    if dest:
        stmt = stmt.where(Shipment.dest_code == dest.upper())
    if customer:
        stmt = stmt.where(Shipment.customer == customer)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    col = SORTABLE.get(sort, Shipment.risk_score)
    stmt = stmt.order_by(desc(col) if order == "desc" else asc(col), Shipment.id)
    items = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=[ShipmentListItem.model_validate(s) for s in items], total=total, page=page, page_size=page_size)


@router.get("/customers")
def customers(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return sorted(db.scalars(select(Shipment.customer).distinct()).all())


def _get(db: Session, ref: str) -> Shipment:
    stmt = select(Shipment).options(selectinload(Shipment.events))
    stmt = stmt.where(Shipment.id == int(ref)) if ref.isdigit() else stmt.where(Shipment.tracking_no == ref.upper())
    sh = db.scalar(stmt)
    if not sh:
        raise HTTPException(404, "Shipment not found")
    return sh


@router.get("/{ref}", response_model=ShipmentDetail)
def get_shipment(ref: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sh = _get(db, ref)
    detail = ShipmentDetail.model_validate(sh)
    detail.open_case_id = db.scalar(
        select(ExceptionCase.id).where(ExceptionCase.shipment_id == sh.id, ExceptionCase.status.in_(OPEN_CASE_STATUSES))
    )
    return detail


@router.get("/{ref}/actions")
def shipment_actions(ref: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sh = _get(db, ref)
    rows = db.scalars(select(MitigationAction).where(MitigationAction.shipment_id == sh.id).order_by(MitigationAction.applied_at.desc())).all()
    return [{"id": a.id, "kind": a.kind, "option": a.option, "risk_before": a.risk_before, "risk_after": a.risk_after,
             "applied_at": a.applied_at, "case_id": a.case_id} for a in rows]


@router.post("/{ref}/mitigation-options")
def mitigation_options(ref: str, body: MitigationRequest, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sh = _get(db, ref)
    try:
        opts = generate_options(db, sh, sim_now(db), (body.weight_time, body.weight_cost, body.weight_co2))
    except NotMitigable as e:
        raise HTTPException(409, str(e)) from None
    return {"shipment_id": sh.id, "options": [{k: v for k, v in o.items() if k != "legs"} for o in opts]}


@router.post("/{ref}/mitigate")
def mitigate(ref: str, body: ApplyMitigation, request: Request, user: User = Depends(operator), db: Session = Depends(get_db)):
    sh = _get(db, ref)
    case = db.get(ExceptionCase, body.case_id) if body.case_id else db.scalar(
        select(ExceptionCase).where(ExceptionCase.shipment_id == sh.id, ExceptionCase.status.in_(OPEN_CASE_STATUSES)))
    if case and case.shipment_id != sh.id:
        raise HTTPException(400, "Case does not belong to this shipment")
    try:
        result = apply_option(db, sh, body.option_id, sim_now(db), user.id, case,
                              (body.weight_time, body.weight_cost, body.weight_co2))
    except NotMitigable as e:
        raise HTTPException(409, str(e)) from None
    from app.core.events import bus

    bus.publish("shipment.mitigated", {"id": sh.id, "tracking_no": sh.tracking_no, "option": result["id"], "risk": result["risk"]})
    return result
