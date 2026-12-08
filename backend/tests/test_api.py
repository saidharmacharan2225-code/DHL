"""Integration tests against the real FastAPI app, database and model."""

from app.core.security import login_limiter, stream_tickets
from tests.conftest import ADMIN


# ------------------------------------------------------------------- auth
def test_health_and_metrics(client):
    assert client.get("/api/health").json() == {"status": "ok", "model_loaded": True}
    body = client.get("/api/metrics").text
    assert "http_requests_total" in body


def test_login_rejects_bad_password(client):
    login_limiter.reset()
    r = client.post("/api/auth/login", json={"email": ADMIN[0], "password": "wrong-password-1"})
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Invalid email or password"
    assert "X-Request-ID" in r.headers


def test_login_rate_limited(client):
    login_limiter.reset()
    codes = [client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x"}).status_code for _ in range(10)]
    assert codes[-1] == 429 and 401 in codes
    login_limiter.reset()


def test_protected_routes_need_token(client):
    assert client.get("/api/shipments").status_code == 401
    r = client.get("/api/shipments", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


def test_me_and_validation_errors(client, admin_h):
    me = client.get("/api/auth/me", headers=admin_h).json()
    assert me["role"] == "admin"
    r = client.post("/api/users", headers=admin_h, json={"email": "bad", "full_name": "X", "role": "analyst", "password": "short"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_role_based_access(client, analyst_h, controller_h):
    assert client.get("/api/users", headers=analyst_h).status_code == 403
    assert client.get("/api/users", headers=controller_h).status_code == 403
    r = client.post("/api/disruptions", headers=analyst_h,
                    json={"kind": "weather", "title": "Test storm", "hub_code": "FRA", "severity": 0.5})
    assert r.status_code == 403


def test_user_lifecycle(client, admin_h):
    r = client.post("/api/users", headers=admin_h, json={
        "email": "new.controller@example.com", "full_name": "New Controller", "role": "controller", "password": "Strong#Pass123"})
    assert r.status_code == 201, r.text
    uid = r.json()["id"]
    assert client.post("/api/users", headers=admin_h, json={
        "email": "new.controller@example.com", "full_name": "Dup", "role": "analyst", "password": "Strong#Pass123"}).status_code == 409
    login_limiter.reset()
    assert client.post("/api/auth/login", json={"email": "new.controller@example.com", "password": "Strong#Pass123"}).status_code == 200
    r = client.patch(f"/api/users/{uid}", headers=admin_h, json={"is_active": False})
    assert r.json()["is_active"] is False
    login_limiter.reset()
    assert client.post("/api/auth/login", json={"email": "new.controller@example.com", "password": "Strong#Pass123"}).status_code == 401
    me = client.get("/api/auth/me", headers=admin_h).json()
    assert client.patch(f"/api/users/{me['id']}", headers=admin_h, json={"role": "analyst"}).status_code == 400


# -------------------------------------------------------------- shipments
def test_shipment_listing_filters_and_paging(client, analyst_h):
    r = client.get("/api/shipments?scope=live&page_size=10", headers=analyst_h).json()
    assert r["total"] > 0 and len(r["items"]) <= 10
    risks = [s["risk_score"] for s in r["items"]]
    assert risks == sorted(risks, reverse=True)
    hist = client.get("/api/shipments?scope=history&status=delivered&page_size=5", headers=analyst_h).json()
    assert hist["total"] >= 1000 and all(s["is_historical"] for s in hist["items"])
    tn = r["items"][0]["tracking_no"]
    found = client.get(f"/api/shipments?q={tn[-6:]}", headers=analyst_h).json()
    assert any(s["tracking_no"] == tn for s in found["items"])
    express = client.get("/api/shipments?scope=all&service_level=express&page_size=50", headers=analyst_h).json()
    assert all(s["service_level"] == "express" for s in express["items"])


def test_shipment_detail(client, analyst_h):
    item = client.get("/api/shipments?scope=live&page_size=1", headers=analyst_h).json()["items"][0]
    d = client.get(f"/api/shipments/{item['tracking_no']}", headers=analyst_h).json()
    assert d["id"] == item["id"] and d["legs"] and d["events"]
    assert d["data_label"] == "SIMULATED"
    assert client.get("/api/shipments/SN0000000000", headers=analyst_h).status_code == 404


def _risky_mitigable(client, h):
    items = client.get("/api/shipments?scope=live&status=booked,at_hub,in_transit&page_size=50", headers=h).json()["items"]
    return items[0]


def test_mitigation_options_and_apply(client, controller_h, analyst_h):
    sh = _risky_mitigable(client, controller_h)
    r = client.post(f"/api/shipments/{sh['id']}/mitigation-options", headers=controller_h, json={})
    assert r.status_code == 200, r.text
    opts = r.json()["options"]
    assert opts[0].get("recommended") is True
    assert any(o["id"] == "keep" for o in opts)
    scores = [o["score"] for o in opts]
    assert scores == sorted(scores)
    choice = next((o for o in opts if o["id"] != "keep"), opts[0])
    # analysts may look but not act
    assert client.post(f"/api/shipments/{sh['id']}/mitigate", headers=analyst_h, json={"option_id": choice["id"]}).status_code == 403
    r = client.post(f"/api/shipments/{sh['id']}/mitigate", headers=controller_h, json={"option_id": choice["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["risk"] == choice["risk"]
    actions = client.get(f"/api/shipments/{sh['id']}/actions", headers=controller_h).json()
    assert actions and actions[0]["kind"] == choice["kind"]
    bad = client.post(f"/api/shipments/{sh['id']}/mitigate", headers=controller_h, json={"option_id": "nope"})
    assert bad.status_code == 409


def test_delivered_shipment_cannot_be_mitigated(client, controller_h):
    hist = client.get("/api/shipments?scope=history&page_size=1", headers=controller_h).json()["items"][0]
    r = client.post(f"/api/shipments/{hist['id']}/mitigation-options", headers=controller_h, json={})
    assert r.status_code == 409


# ------------------------------------------------------------- exceptions
def test_exception_workflow(client, controller_h, analyst_h, admin_h):
    page = client.get("/api/exceptions?status=all", headers=analyst_h).json()
    assert page["total"] > 0
    case = next(c for c in page["items"] if c["status"] == "open")
    cid = case["id"]
    users = client.get("/api/users/directory", headers=analyst_h).json()
    controller = next(u for u in users if u["role"] == "controller")
    r = client.patch(f"/api/exceptions/{cid}", headers=controller_h, json={"assignee_id": controller["id"]})
    assert r.status_code == 200 and r.json()["status"] == "acknowledged" and r.json()["assignee_name"]
    assert client.patch(f"/api/exceptions/{cid}", headers=controller_h, json={"status": "resolved"}).status_code == 422
    note = client.post(f"/api/exceptions/{cid}/notes", headers=controller_h, json={"body": "Called the consignee."})
    assert note.status_code == 201
    r = client.patch(f"/api/exceptions/{cid}", headers=controller_h,
                     json={"status": "resolved", "resolution_code": "customer_informed", "resolution_note": "Agreed new date"})
    assert r.json()["status"] == "resolved" and r.json()["notes"][0]["body"] == "Called the consignee."
    assert client.patch(f"/api/exceptions/{cid}", headers=controller_h, json={"status": "mitigating"}).status_code == 409
    assert client.patch(f"/api/exceptions/{cid}", headers=analyst_h, json={"status": "open"}).status_code == 403
    audit = client.get("/api/audit?action=case.", headers=admin_h).json()
    assert any(a["entity_id"] == str(cid) for a in audit["items"])


# ------------------------------------------------------------ disruptions
def test_disruption_injection_raises_risk(client, controller_h):
    from app.db.models import Shipment
    from app.db.session import SessionLocal
    from app.services.risk import ACTIVE_STATUSES, score_shipments
    from app.sim.world import current_conditions, get_sim_clock

    with SessionLocal() as db:
        target = db.query(Shipment).filter(Shipment.is_historical.is_(False), Shipment.status.in_(("booked",))).first()
        hub = target.legs[-1]["to"]
        before = target.risk_score

    r = client.post("/api/disruptions", headers=controller_h, json={
        "kind": "strike", "title": "Test strike", "hub_code": hub, "severity": 0.95, "radius_km": 50, "duration_hours": 48})
    assert r.status_code == 201, r.text
    d = r.json()
    assert hub in d["affected_hubs"] and d["source"] == "manual" and d["affected_shipments"] >= 1

    with SessionLocal() as db:
        now, _ = get_sim_clock(db)
        cong, sev, _ = current_conditions(db)
        live = db.query(Shipment).filter(Shipment.is_historical.is_(False), Shipment.status.in_(ACTIVE_STATUSES)).all()
        score_shipments(db, live, now, cong, sev)
        db.commit()
        after = db.get(Shipment, target.id).risk_score
    assert after > before

    assert client.post(f"/api/disruptions/{d['id']}/end", headers=controller_h).json()["active"] is False
    assert client.post(f"/api/disruptions/{d['id']}/end", headers=controller_h).status_code == 409
    assert client.post("/api/disruptions", headers=controller_h, json={
        "kind": "strike", "title": "Bad hub", "hub_code": "XXX", "severity": 0.5}).status_code == 422


# -------------------------------------------------------------- analytics
def test_analytics_endpoints(client, analyst_h):
    o = client.get("/api/analytics/overview", headers=analyst_h).json()
    assert o["active_shipments"] > 0 and o["data_label"] == "SIMULATED"
    assert 0 <= o["on_time_rate_30d"] <= 1
    trends = client.get("/api/analytics/trends?days=60", headers=analyst_h).json()
    assert len(trends) > 20 and all(0 <= t["on_time_rate"] <= 1 for t in trends)
    causes = client.get("/api/analytics/delay-causes", headers=analyst_h).json()
    assert causes["delivered_late"]
    lanes = client.get("/api/analytics/lanes?min_volume=5", headers=analyst_h).json()
    assert lanes == sorted(lanes, key=lambda x: -x["late_rate"])
    em = {e["mode"]: e for e in client.get("/api/analytics/emissions", headers=analyst_h).json()}
    assert em["air"]["g_per_tkm"] > em.get("ocean", {"g_per_tkm": 0})["g_per_tkm"]
    dist = client.get("/api/analytics/risk-distribution", headers=analyst_h).json()
    assert len(dist) == 10 and sum(b["count"] for b in dist) == o["active_shipments"]
    assert client.get("/api/analytics/service-levels", headers=analyst_h).json()


# --------------------------------------------------- models / notifications
def test_models_and_retrain(client, admin_h, analyst_h):
    models = client.get("/api/models", headers=analyst_h).json()
    assert models and models[0]["is_active"] and models[0]["metrics"]["roc_auc"] > 0.7
    assert client.post("/api/models/retrain", headers=analyst_h).status_code == 403
    r = client.post("/api/models/retrain", headers=admin_h)
    assert r.status_code == 202
    after = client.get("/api/models", headers=admin_h).json()
    assert len(after) == len(models) + 1  # TestClient runs background tasks before returning
    assert sum(m["is_active"] for m in after) == 1
    assert client.post(f"/api/models/{models[0]['version']}/activate", headers=admin_h).json()["is_active"]


def test_notifications(client, controller_h):
    n = client.get("/api/notifications", headers=controller_h).json()
    count = client.get("/api/notifications/unread-count", headers=controller_h).json()["count"]
    assert n["total"] >= count
    assert client.post("/api/notifications/read", headers=controller_h).status_code == 204
    assert client.get("/api/notifications/unread-count", headers=controller_h).json()["count"] == 0


def test_stream_ticket_is_single_use(client, analyst_h):
    ticket = client.post("/api/auth/stream-ticket", headers=analyst_h).json()["ticket"]
    assert stream_tickets.redeem(ticket) is not None
    assert stream_tickets.redeem(ticket) is None
    assert client.get("/api/stream?ticket=" + "x" * 20).status_code == 401


def test_network_and_status(client, analyst_h):
    hubs = client.get("/api/network/hubs", headers=analyst_h).json()
    assert len(hubs) == 30 and all(0 <= h["congestion"] <= 1 for h in hubs)
    assert client.get("/api/network/lanes?mode=ocean", headers=analyst_h).json()
    st = client.get("/api/system/status", headers=analyst_h).json()
    assert st["model_version"] and st["data_label"] == "SIMULATED"
