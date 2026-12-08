from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import case as sql_case
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.deps import audit, get_current_user, operator
from app.core.events import bus
from app.db.models import CaseNote, ExceptionCase, MitigationAction, Shipment, User, utcnow
from app.db.session import get_db
from app.schemas import CaseDetail, CaseNoteOut, CaseOut, CaseUpdate, NoteIn, Page
from app.services.risk import OPEN_CASE_STATUSES

router = APIRouter(prefix="/exceptions", tags=["exceptions"])

TRANSITIONS = {
    "open": {"acknowledged", "mitigating", "resolved", "dismissed"},
    "acknowledged": {"mitigating", "resolved", "dismissed", "open"},
    "mitigating": {"resolved", "acknowledged"},
    "resolved": {"open"},
    "dismissed": {"open"},
}
SEVERITY_ORDER = sql_case({"critical": 0, "high": 1, "medium": 2, "low": 3}, value=ExceptionCase.severity)


def to_out(c: ExceptionCase, now: datetime) -> CaseOut:
    sh = c.shipment
    end = c.resolved_at or now
    return CaseOut(
        id=c.id, shipment_id=c.shipment_id, tracking_no=sh.tracking_no, lane=f"{sh.origin_code} > {sh.dest_code}",
        service_level=sh.service_level, status=c.status, severity=c.severity, root_cause=c.root_cause,
        risk_score_at_open=c.risk_score_at_open, current_risk=sh.risk_score, summary=c.summary,
        assignee_id=c.assignee_id, assignee_name=c.assignee.full_name if c.assignee else None,
        opened_at=c.opened_at, sla_due_at=c.sla_due_at,
        sla_breached=(c.acknowledged_at or end) > c.sla_due_at,
        acknowledged_at=c.acknowledged_at, resolved_at=c.resolved_at,
        resolution_code=c.resolution_code, resolution_note=c.resolution_note,
    )


@router.get("", response_model=Page[CaseOut])
def list_cases(
    status: str | None = Query(default="active"),
    severity: str | None = None,
    root_cause: str | None = None,
    assignee: str | None = None,
    q: str | None = Query(default=None, max_length=60),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(ExceptionCase).join(Shipment)
    if status == "active":
        stmt = stmt.where(ExceptionCase.status.in_(OPEN_CASE_STATUSES))
    elif status and status != "all":
        stmt = stmt.where(ExceptionCase.status.in_(status.split(",")))
    if severity:
        stmt = stmt.where(ExceptionCase.severity.in_(severity.split(",")))
    if root_cause:
        stmt = stmt.where(ExceptionCase.root_cause == root_cause)
    if assignee == "me":
        stmt = stmt.where(ExceptionCase.assignee_id == user.id)
    elif assignee == "unassigned":
        stmt = stmt.where(ExceptionCase.assignee_id.is_(None))
    if q:
        stmt = stmt.where(Shipment.tracking_no.ilike(f"%{q.strip()}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.options(joinedload(ExceptionCase.shipment), joinedload(ExceptionCase.assignee))
        .order_by(SEVERITY_ORDER, ExceptionCase.sla_due_at).offset((page - 1) * page_size).limit(page_size)
    ).unique().all()
    now = utcnow()
    return Page(items=[to_out(c, now) for c in rows], total=total, page=page, page_size=page_size)


def _load(db: Session, case_id: int) -> ExceptionCase:
    c = db.scalar(select(ExceptionCase).where(ExceptionCase.id == case_id).options(
        joinedload(ExceptionCase.shipment), joinedload(ExceptionCase.assignee),
        selectinload(ExceptionCase.notes).joinedload(CaseNote.author)))
    if not c:
        raise HTTPException(404, "Exception case not found")
    return c


def _detail(db: Session, c: ExceptionCase) -> CaseDetail:
    base = to_out(c, utcnow())
    actions = db.scalars(select(MitigationAction).where(MitigationAction.case_id == c.id).order_by(MitigationAction.applied_at)).all()
    return CaseDetail(
        **base.model_dump(),
        notes=[CaseNoteOut(id=n.id, body=n.body, created_at=n.created_at, author_name=n.author.full_name if n.author else "System") for n in c.notes],
        actions=[{"id": a.id, "kind": a.kind, "title": a.option.get("title"), "risk_before": a.risk_before,
                  "risk_after": a.risk_after, "applied_at": a.applied_at} for a in actions],
    )


@router.get("/{case_id}", response_model=CaseDetail)
def get_case(case_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _detail(db, _load(db, case_id))


@router.patch("/{case_id}", response_model=CaseDetail)
def update_case(case_id: int, body: CaseUpdate, request: Request, user: User = Depends(operator), db: Session = Depends(get_db)):
    c = _load(db, case_id)
    now = utcnow()
    changes: dict = {}
    if body.status and body.status != c.status:
        if body.status not in TRANSITIONS[c.status]:
            raise HTTPException(409, f"Cannot move a case from {c.status} to {body.status}")
        if body.status in ("resolved", "dismissed") and not body.resolution_code:
            raise HTTPException(422, "A resolution code is required to close a case")
        changes["status"] = [c.status, body.status]
        c.status = body.status
        if body.status in ("acknowledged", "mitigating") and not c.acknowledged_at:
            c.acknowledged_at = now
        if body.status in ("resolved", "dismissed"):
            c.resolved_at = now
            c.resolution_code = body.resolution_code
            c.resolution_note = body.resolution_note
        if body.status == "open":
            c.resolved_at = None
            c.resolution_code = None
    if body.unassign:
        changes["assignee"] = [c.assignee_id, None]
        c.assignee_id = None
    elif body.assignee_id is not None and body.assignee_id != c.assignee_id:
        assignee = db.get(User, body.assignee_id)
        if not assignee or not assignee.is_active or assignee.role not in ("admin", "controller"):
            raise HTTPException(422, "Assignee must be an active controller or admin")
        changes["assignee"] = [c.assignee_id, assignee.id]
        c.assignee_id = assignee.id
        if c.status == "open":
            c.status = "acknowledged"
            c.acknowledged_at = c.acknowledged_at or now
    if not changes:
        raise HTTPException(400, "No changes supplied")
    audit(db, request, user, "case.updated", "exception_case", c.id, **changes)
    db.commit()
    bus.publish("exception.updated", {"id": c.id, "status": c.status})
    db.expire_all()
    return _detail(db, _load(db, case_id))


@router.post("/{case_id}/notes", response_model=CaseNoteOut, status_code=201)
def add_note(case_id: int, body: NoteIn, request: Request, user: User = Depends(operator), db: Session = Depends(get_db)):
    c = _load(db, case_id)
    note = CaseNote(case_id=c.id, author_id=user.id, body=body.body.strip())
    db.add(note)
    audit(db, request, user, "case.note_added", "exception_case", c.id)
    db.commit()
    return CaseNoteOut(id=note.id, body=note.body, created_at=note.created_at, author_name=user.full_name)
