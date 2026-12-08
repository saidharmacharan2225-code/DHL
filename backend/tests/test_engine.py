from sqlalchemy import func, select

from app.db.models import ExceptionCase, Shipment, TrackingEvent
from app.db.session import SessionLocal
from app.sim.engine import Engine
from app.sim.world import get_sim_clock, training_records


def test_ticks_move_shipments_to_delivery_and_close_cases(client):
    with SessionLocal() as db:
        engine = Engine(99)
        start, tick0 = get_sim_clock(db)
        delivered_before = db.scalar(select(func.count()).select_from(Shipment).where(
            Shipment.is_historical.is_(False), Shipment.status == "delivered")) or 0
        events_before = db.scalar(select(func.count()).select_from(TrackingEvent)) or 0
        for _ in range(30):
            summary = engine.tick(db, minutes=240)  # 5 simulated days
        now, tick = get_sim_clock(db)
        assert tick == tick0 + 30
        assert (now - start).total_seconds() == 30 * 240 * 60
        assert summary["active"] > 0
        delivered = db.scalars(select(Shipment).where(Shipment.is_historical.is_(False), Shipment.status == "delivered")).all()
        assert len(delivered) > delivered_before
        assert (db.scalar(select(func.count()).select_from(TrackingEvent)) or 0) > events_before
        for sh in delivered:
            assert sh.actual_arrival is not None and sh.delay_hours is not None
            gt = sh.sim_state["gt"]
            if not sh.mitigated:
                assert len(gt["leg_delays"]) == len(sh.legs)
            kinds = [e.event_type for e in sh.events]
            assert kinds[-1] == "delivered"
        open_on_delivered = db.scalar(select(func.count()).select_from(ExceptionCase).join(Shipment).where(
            Shipment.status == "delivered", ExceptionCase.status.in_(("open", "acknowledged", "mitigating"))))
        assert open_on_delivered == 0
        # live deliveries become usable training data
        assert len(training_records(db)) > 1200
        types = {k for k, _ in engine.events}
        assert {"tick", "shipment.event"} <= types


def test_history_is_entirely_in_the_past(client):
    with SessionLocal() as db:
        now, _ = get_sim_clock(db)
        latest = db.scalar(select(func.max(Shipment.actual_arrival)).where(Shipment.is_historical.is_(True)))
        assert latest is not None and latest < now
