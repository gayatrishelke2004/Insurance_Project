"""Authorization boundaries: roles, ownership, regions, internal endpoints."""

from helpers import approved_application, apply, pay, quote, today_iso


def test_unauthenticated_and_bad_tokens(system):
    assert system.application.get("/api/v1/applications").status_code == 401
    assert system.application.get("/api/v1/applications", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert system.policy.get("/api/v1/policies").status_code == 401


def test_wrong_password(system):
    r = system.identity.post("/api/v1/auth/login", json={"email": "client@demo.test", "password": "wrong-password"})
    assert r.status_code == 401


def test_registration_cannot_create_staff(system):
    r = system.identity.post("/api/v1/auth/register", json={
        "email": "new@demo.test", "password": "LongEnough123!", "display_name": "New", "region": "EAST", "role": "admin"})
    assert r.status_code == 201
    assert r.json()["user"]["role"] == "client"


def test_internal_endpoints_require_service_token(system):
    assert system.application.get("/internal/applications/1").status_code == 403
    assert system.catalog.get("/internal/plans/1").status_code == 403
    assert system.policy.post("/internal/policies/issue", json={"application_id": 1, "payment_id": "x"}).status_code == 403
    r = system.application.get("/internal/applications/1", headers={"X-Service-Token": "wrong"})
    assert r.status_code == 403


def test_client_cannot_see_other_clients_records(system, client_h, client2_h, agent_north_h):
    a = approved_application(system, client_h, agent_north_h)
    assert system.application.get(f"/api/v1/applications/{a['id']}", headers=client2_h).status_code == 404
    assert system.application.get("/api/v1/applications", headers=client2_h).json() == []
    # client2 cannot pay for client1's application
    r = system.payment.post("/api/v1/payments", json={"application_id": a["id"]}, headers={**client2_h, "Idempotency-Key": "steal-attempt-1"})
    assert r.status_code == 404
    pay(system, client_h, a["id"])
    pol = system.policy.get("/api/v1/policies", headers=client_h).json()[0]
    assert system.policy.get(f"/api/v1/policies/{pol['id']}", headers=client2_h).status_code == 404
    r = system.claims.post("/api/v1/claims", headers=client2_h, json={
        "policy_id": pol["id"], "service_date": today_iso(), "provider_name": "X Clinic",
        "description": "Synthetic", "amount_claimed": "10", "synthetic_data_confirmed": True})
    assert r.status_code == 404


def test_client_cannot_use_staff_actions(system, client_h):
    a = apply(system, client_h, quote(system, client_h)["id"])
    assert system.underwriting.post(f"/api/v1/reviews/{a['id']}/start", headers=client_h).status_code == 403
    assert system.underwriting.post(f"/api/v1/reviews/{a['id']}/decision", headers=client_h,
                                    json={"decision": "APPROVED", "note": "self", "demo_acknowledged": True}).status_code == 403
    plan = {"code": "HACK", "name": "Hack", "tier": "GOLD", "summary": "x", "deductible": 0, "out_of_pocket_max": 0,
            "coinsurance_pct": 0, "primary_care_copay": 0, "benefits": [], "base_monthly_rate": "1"}
    assert system.catalog.post("/api/v1/plans", json=plan, headers=client_h).status_code == 403


def test_agent_limited_to_region(system, client_h, client2_h, agent_north_h, agent_south_h, admin_h):
    north_app = apply(system, client_h, quote(system, client_h, region="NORTH")["id"])
    south_app = apply(system, client2_h, quote(system, client2_h, region="SOUTH")["id"])

    north_ids = [a["id"] for a in system.application.get("/api/v1/applications", headers=agent_north_h).json()]
    assert north_ids == [north_app["id"]]
    assert system.application.get(f"/api/v1/applications/{south_app['id']}", headers=agent_north_h).status_code == 404
    # The south agent cannot review a north application
    assert system.underwriting.post(f"/api/v1/reviews/{north_app['id']}/start", headers=agent_south_h).status_code == 404
    # Admin sees everything
    assert len(system.application.get("/api/v1/applications", headers=admin_h).json()) == 2


def test_agent_cannot_manage_plans_admin_can(system, agent_north_h, admin_h):
    plan = {"code": "DEMO-TEST", "name": "Demo Test Plan", "tier": "SILVER", "summary": "Synthetic", "deductible": 2000,
            "out_of_pocket_max": 6000, "coinsurance_pct": 25, "primary_care_copay": 20, "benefits": ["Preventive"],
            "base_monthly_rate": "222.00"}
    assert system.catalog.post("/api/v1/plans", json=plan, headers=agent_north_h).status_code == 403
    r = system.catalog.post("/api/v1/plans", json=plan, headers=admin_h)
    assert r.status_code == 201
    pid = r.json()["id"]
    assert system.catalog.post(f"/api/v1/plans/{pid}/retire", headers=admin_h).json()["active"] is False
    assert pid not in [p["id"] for p in system.catalog.get("/api/v1/plans").json()]
    # Retired plans cannot be quoted
    r = system.quote.post("/api/v1/quotes", json={"plan_id": pid, "age": 30, "coverage": "INDIVIDUAL", "region": "NORTH"})
    assert r.status_code == 422


def test_decision_requires_review_state(system, client_h, agent_north_h):
    a = apply(system, client_h, quote(system, client_h)["id"])
    r = system.underwriting.post(f"/api/v1/reviews/{a['id']}/decision", headers=agent_north_h,
                                 json={"decision": "APPROVED", "note": "skip review", "demo_acknowledged": True})
    assert r.status_code == 409
