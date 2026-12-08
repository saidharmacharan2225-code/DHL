import asyncio
import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, StreamingResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.api.deps import admin_only, audit, get_current_user
from app.core.config import get_settings
from app.core.events import bus
from app.core.metrics import metrics
from app.core.security import stream_tickets
from app.db.models import AuditLog, ModelVersion, Notification, User
from app.db.session import SessionLocal, get_db
from app.ml.model import predictor
from app.schemas import AuditOut, ModelVersionOut, NotificationOut, Page
from app.services.training import TrainingInProgress, activate, train_and_register
from app.sim.world import get_sim_clock

router = APIRouter(tags=["system"])


# ------------------------------------------------------------------ models
@router.get("/models", response_model=list[ModelVersionOut])
def list_models(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(ModelVersion).order_by(ModelVersion.id.desc())).all()


def _retrain_job(actor: str) -> None:
    with SessionLocal() as db:
        try:
            mv = train_and_register(db, trained_by=actor)
            bus.publish("model.trained", {"version": mv.version, "active": mv.is_active, "roc_auc": mv.metrics["roc_auc"]})
        except TrainingInProgress:
            pass
        except Exception as e:  # surfaced to clients through the event stream
            bus.publish("model.failed", {"error": str(e)})
            raise


@router.post("/models/retrain", status_code=202)
def retrain(background: BackgroundTasks, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    audit(db, request, user, "model.retrain_requested", "model")
    db.commit()
    background.add_task(_retrain_job, user.email)
    return {"status": "accepted", "message": "Training started. A model.trained event follows when it finishes."}


@router.post("/models/{version}/activate", response_model=ModelVersionOut)
def activate_model(version: str, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    mv = db.scalar(select(ModelVersion).where(ModelVersion.version == version))
    if not mv:
        raise HTTPException(404, "Model version not found")
    activate(db, mv)
    audit(db, request, user, "model.activated", "model", mv.version)
    db.commit()
    bus.publish("model.trained", {"version": mv.version, "active": True, "roc_auc": mv.metrics["roc_auc"]})
    return mv


# ----------------------------------------------------------- notifications
@router.get("/notifications", response_model=Page[NotificationOut])
def notifications(unread_only: bool = False, page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100),
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(Notification.read.is_(False))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.order_by(Notification.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/notifications/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"count": db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user.id, Notification.read.is_(False))) or 0}


@router.post("/notifications/read", status_code=204)
def mark_read(ids: list[int] | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = update(Notification).where(Notification.user_id == user.id)
    if ids:
        stmt = stmt.where(Notification.id.in_(ids))
    db.execute(stmt.values(read=True))
    db.commit()


# ------------------------------------------------------------------- audit
@router.get("/audit", response_model=Page[AuditOut])
def audit_log(action: str | None = None, page: int = Query(default=1, ge=1), page_size: int = Query(default=50, ge=1, le=200),
              _: User = Depends(admin_only), db: Session = Depends(get_db)):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.options(joinedload(AuditLog.actor)).order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    items = [AuditOut(id=r.id, actor_email=r.actor.email if r.actor else None, action=r.action, entity_type=r.entity_type,
                      entity_id=r.entity_id, detail=r.detail or {}, ip=r.ip, created_at=r.created_at) for r in rows]
    return Page(items=items, total=total, page=page, page_size=page_size)


# ------------------------------------------------------------------ status
@router.get("/system/status")
def system_status(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now, tick = get_sim_clock(db)
    s = get_settings()
    return {"sim_now": now, "tick": tick, "sim_enabled": s.sim_enabled, "minutes_per_tick": s.sim_minutes_per_tick,
            "tick_seconds": s.sim_tick_seconds, "model_version": predictor.version, "stream_clients": bus.subscriber_count,
            "risk_threshold": s.risk_threshold, "data_label": "SIMULATED"}


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok", "model_loaded": predictor.ready}


@router.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics():
    return metrics.render()


# ------------------------------------------------------------------ stream
@router.get("/stream")
async def stream(request: Request, ticket: str = Query(min_length=10, max_length=400)):
    if stream_tickets.redeem(ticket) is None:
        raise HTTPException(401, "Invalid or expired stream ticket")
    settings = get_settings()
    on_demand = settings.sim_enabled and settings.sim_mode == "on_demand"
    wait = settings.sim_tick_seconds if on_demand else 15
    queue = bus.subscribe()

    async def gen():
        from app.sim.ondemand import ticker

        try:
            yield "retry: 3000\n\n"
            yield f"data: {json.dumps({'type': 'hello', 'data': {}})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=wait)
                    yield f"data: {msg}\n\n"
                except TimeoutError:
                    # On serverless hosts an open stream is what keeps the world moving.
                    if on_demand and await asyncio.to_thread(ticker.maybe_tick):
                        continue
                    yield ": keep-alive\n\n"
        finally:
            bus.unsubscribe(queue)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
