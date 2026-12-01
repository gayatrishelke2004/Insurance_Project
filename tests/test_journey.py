"""Main client journey: compare → quote → apply → staff decision → sandbox payment → policy → claim."""

from helpers import apply, pay, quote, today_iso


def test_health_endpoints(system):
    for name, c in system.clients.items():
        assert c.get("/health/live").json()["status"] == "ok", name
        r = c.get("/health/ready")
        assert r.status_code == 200 and r.json()["database"] == "up", name


def test_full_journey(system, client_h, agent_north_h):
    # Compare at least two synthetic plans
    plans = system.catalog.get("/api/v1/plans").json()
    assert len(plans) >= 2
    assert all("Illustrative" in p["illustrative_note"] for p in plans)

    # Illustrative quote
    q = quote(system, client_h, plan_id=plans[1]["id"], age=35, region="NORTH")
    assert q["illustrative"] is True and "ILLUSTRATIVE" in q["disclaimer"]
    assert float(q["monthly_premium"]) > 0

    # Apply and see status
    a = apply(system, client_h, q["id"])
    assert a["status"] == "SUBMITTED"
    assert system.application.get(f"/api/v1/applications/{a['id']}", headers=client_h).json()["status"] == "SUBMITTED"

    # Payment not possible before an approval decision
    r = system.payment.post("/api/v1/payments", json={"application_id": a["id"]},
                            headers={**client_h, "Idempotency-Key": "early-attempt-1"})
    assert r.status_code == 409

    # Staff: start review, request info, client responds, staff approves (explicit demo decision)
    u = system.underwriting
    assert u.post(f"/api/v1/reviews/{a['id']}/start", headers=agent_north_h).status_code == 200
    r = u.post(f"/api/v1/reviews/{a['id']}/request-info", headers=agent_north_h, json={"note": "Please confirm synthetic address"})
    assert r.json()["status"] == "INFO_REQUESTED"
    r = system.application.post(f"/api/v1/applications/{a['id']}/respond", headers=client_h, json={"message": "123 Demo St (synthetic)"})
    assert r.json()["status"] == "UNDER_REVIEW"
    r = u.post(f"/api/v1/reviews/{a['id']}/decision", headers=agent_north_h,
               json={"decision": "APPROVED", "note": "Looks fine", "demo_acknowledged": False})
    assert r.status_code == 422  # must acknowledge demo
    r = u.post(f"/api/v1/reviews/{a['id']}/decision", headers=agent_north_h,
               json={"decision": "APPROVED", "note": "Looks fine", "demo_acknowledged": True})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    reviews = u.get(f"/api/v1/reviews/{a['id']}", headers=agent_north_h).json()
    assert [rv["action"] for rv in reviews] == ["START_REVIEW", "REQUEST_INFO", "DECISION_APPROVED"]

    # No policy yet: approval alone is not enough
    assert system.policy.get("/api/v1/policies", headers=client_h).json() == []

    # Sandbox payment succeeds → policy issued
    result = pay(system, client_h, a["id"], "success")
    assert result["payment"]["status"] == "SUCCEEDED"
    assert result["payment"]["sandbox"] is True and "no real charge" in result["payment"]["notice"]
    assert result["issuance"] == "issued"

    policies = system.policy.get("/api/v1/policies", headers=client_h).json()
    assert len(policies) == 1
    pol = policies[0]
    assert pol["policy_number"].startswith("DEMO-POL-") and pol["status"] == "ACTIVE"
    assert system.application.get(f"/api/v1/applications/{a['id']}", headers=client_h).json()["status"] == "ISSUED"

    # Claim: submit and track
    r = system.claims.post("/api/v1/claims", headers=client_h, json={
        "policy_id": pol["id"], "service_date": today_iso(), "provider_name": "Demo Clinic",
        "description": "Synthetic routine visit", "amount_claimed": "120.00", "synthetic_data_confirmed": True,
    })
    assert r.status_code == 201, r.text
    claim = r.json()
    assert claim["status"] == "SUBMITTED" and claim["claim_number"].startswith("DEMO-CLM-")
    r = system.claims.post(f"/api/v1/claims/{claim['id']}/status", headers=agent_north_h, json={"status": "IN_REVIEW", "note": "Reviewing"})
    assert r.json()["status"] == "IN_REVIEW"
    tracked = system.claims.get(f"/api/v1/claims/{claim['id']}", headers=client_h).json()
    assert tracked["status"] == "IN_REVIEW" and len(tracked["history"]) == 2


def test_declined_application_cannot_be_paid(system, client_h, agent_north_h):
    a = apply(system, client_h, quote(system, client_h)["id"])
    system.underwriting.post(f"/api/v1/reviews/{a['id']}/start", headers=agent_north_h)
    r = system.underwriting.post(f"/api/v1/reviews/{a['id']}/decision", headers=agent_north_h,
                                 json={"decision": "DECLINED", "note": "Demo decline", "demo_acknowledged": True})
    assert r.json()["status"] == "DECLINED"
    r = system.payment.post("/api/v1/payments", json={"application_id": a["id"]}, headers={**client_h, "Idempotency-Key": "declined-1234"})
    assert r.status_code == 409


def test_quote_validation_and_no_health_inputs(system):
    r = system.quote.post("/api/v1/quotes", json={"plan_id": 1, "age": 70, "coverage": "INDIVIDUAL", "region": "NORTH"})
    assert r.status_code == 422
    r = system.quote.post("/api/v1/quotes", json={"plan_id": 999, "age": 30, "coverage": "INDIVIDUAL", "region": "NORTH"})
    assert r.status_code == 404
    # Rating is deterministic and illustrative
    a = system.quote.post("/api/v1/quotes", json={"plan_id": 1, "age": 30, "coverage": "FAMILY", "region": "WEST"}).json()
    b = system.quote.post("/api/v1/quotes", json={"plan_id": 1, "age": 30, "coverage": "FAMILY", "region": "WEST"}).json()
    assert a["monthly_premium"] == b["monthly_premium"]
    assert a["owner_id"] is None  # anonymous quote


def test_one_application_per_quote(system, client_h):
    q = quote(system, client_h)
    apply(system, client_h, q["id"])
    r = system.application.post("/api/v1/applications", headers=client_h, json={
        "quote_id": q["id"], "applicant_full_name": "Dup Person", "applicant_date_of_birth": "1990-01-01",
        "contact_email": "dup@demo.test", "synthetic_data_confirmed": True})
    assert r.status_code == 409
