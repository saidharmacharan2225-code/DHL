"""Pieces that let the app run on a serverless host: request-driven ticks, snapshots, signed tickets."""

from pathlib import Path

from app.core.config import get_settings
from app.core.security import stream_tickets
from app.db.models import ModelVersion
from app.db.session import SessionLocal
from app.services.training import resolve_artifact
from app.sim.ondemand import OnDemandTicker
from app.sim.world import get_sim_clock


def test_on_demand_ticker_advances_and_caps(client):
    s = get_settings()
    t = OnDemandTicker()
    assert t.maybe_tick() is False  # nothing owed yet
    with SessionLocal() as db:
        before, tick0 = get_sim_clock(db)
    t._last -= s.sim_tick_seconds * 1000  # pretend a long idle spell
    assert t.maybe_tick() is True
    with SessionLocal() as db:
        after, tick1 = get_sim_clock(db)
    assert tick1 == tick0 + 1
    minutes = (after - before).total_seconds() / 60
    assert minutes == s.sim_max_catchup_ticks * s.sim_minutes_per_tick
    assert t.maybe_tick() is False  # the clock was reset by that tick


def test_ticket_cannot_be_used_as_access_token(client, analyst_h):
    ticket = client.post("/api/auth/stream-ticket", headers=analyst_h).json()["ticket"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {ticket}"}).status_code == 401


def test_access_token_is_not_a_stream_ticket(analyst_h):
    token = analyst_h["Authorization"].split()[1]
    assert stream_tickets.redeem(token) is None


def test_expired_ticket_is_refused():
    from app.core.security import StreamTickets

    short = StreamTickets(ttl_seconds=-5)
    assert short.redeem(short.issue(1)) is None


def test_snapshot_restored_only_into_an_empty_spot(tmp_path, monkeypatch):
    from app import bootstrap as bs

    snap = tmp_path / "seed"
    (snap / "model_store").mkdir(parents=True)
    (snap / "sentinel.db").write_bytes(b"snapshot-db")
    (snap / "model_store" / "delay_risk_v1.joblib").write_bytes(b"model")
    target = tmp_path / "run" / "sentinel.db"
    fake = get_settings().model_copy(update={
        "seed_snapshot_dir": str(snap), "database_url": f"sqlite:///{target.as_posix()}",
        "model_dir": str(tmp_path / "run" / "models")})
    monkeypatch.setattr(bs, "get_settings", lambda: fake)
    assert bs.restore_snapshot() is True
    assert target.read_bytes() == b"snapshot-db"
    assert (tmp_path / "run" / "models" / "delay_risk_v1.joblib").exists()
    target.write_bytes(b"live-data")
    assert bs.restore_snapshot() is False  # never overwrite a running database
    assert target.read_bytes() == b"live-data"


def test_model_file_found_by_name_when_stored_path_is_foreign(client):
    with SessionLocal() as db:
        mv = db.query(ModelVersion).filter(ModelVersion.is_active.is_(True)).one()
        real = resolve_artifact(mv)
        assert real is not None
        mv.artifact_path = "C:\\somewhere\\else\\\\" + Path(real).name
        assert resolve_artifact(mv) == Path(get_settings().model_dir) / Path(real).name
        db.rollback()
