"""Sandbox payment: failure handling, idempotency, duplicate callbacks, issuance guards."""

import json

from payment_service.main import build_webhook

from helpers import approved_application, pay, start_payment


def test_payment_failure_does_not_issue_policy_and_allows_retry(system, client_h, agent_north_h):
    a = approved_application(system, client_h, agent_north_h)
    failed = pay(system, client_h, a["id"], "failure")
    assert failed["payment"]["status"] == "FAILED"
    assert failed["issuance"] == "not_applicable"
    assert system.policy.get("/api/v1/policies", headers=client_h).json() == []
    assert system.application.get(f"/api/v1/applications/{a['id']}", headers=client_h).json()["status"] == "APPROVED"

    # Retry with a new checkout succeeds
    ok = pay(system, client_h, a["id"], "success")
    assert ok["payment"]["status"] == "SUCCEEDED"
    assert len(system.policy.get("/api/v1/policies", headers=client_h).json()) == 1


def test_idempotency_key_required(system, client_h, agent_north_h):
    a = approved_application(system, client_h, agent_north_h)
    r = system.payment.post("/api/v1/payments", json={"application_id": a["id"]}, headers=client_h)
    assert r.status_code == 400


def test_same_idempotency_key_returns_same_payment(system, client_h, agent_north_h):
    a = approved_application(system, client_h, agent_north_h)
    r1 = start_payment(system, client_h, a["id"], key="double-click-key-1")
    r2 = start_payment(system, client_h, a["id"], key="double-click-key-1")
    assert r1.json()["id"] == r2.json()["id"]
    # A different key while a checkout is open reuses it instead of creating a duplicate
    r3 = start_payment(system, client_h, a["id"], key="another-key-2")
    assert r3.json()["id"] == r1.json()["id"]
    assert len(system.payment.get(f"/api/v1/payments?application_id={a['id']}", headers=client_h).json()) == 1


def test_repeated_simulate_and_webhooks_do_not_duplicate(system, client_h, agent_north_h):
    a = approved_application(system, client_h, agent_north_h)
    p = start_payment(system, client_h, a["id"]).json()

    # Same provider event delivered three times
    raw, sig = build_webhook(p["sandbox_reference"], "success", event_id="evt_fixed_123")
    results = [system.payment.post("/api/v1/payments/webhook", content=raw,
                                   headers={"X-Sandbox-Signature": sig, "Content-Type": "application/json"}).json()
               for _ in range(3)]
    assert results[0]["result"] == "applied"
    assert {r["result"] for r in results[1:]} == {"duplicate_ignored"}

    # A *different* late event (e.g. failure) cannot change a terminal payment
    raw2, sig2 = build_webhook(p["sandbox_reference"], "failure")
    r = system.payment.post("/api/v1/payments/webhook", content=raw2, headers={"X-Sandbox-Signature": sig2}).json()
    assert r["result"] == "ignored_terminal_state" and r["payment_status"] == "SUCCEEDED"

    # Simulate again → already final
    r = system.payment.post(f"/api/v1/payments/{p['id']}/sandbox/simulate", json={"outcome": "success"}, headers=client_h)
    assert r.json()["result"] == "already_final"

    # Paying again for the same application is refused
    assert start_payment(system, client_h, a["id"]).status_code == 409

    assert len(system.policy.get("/api/v1/policies", headers=client_h).json()) == 1
    payments = system.payment.get(f"/api/v1/payments?application_id={a['id']}", headers=client_h).json()
    assert [p["status"] for p in payments] == ["SUCCEEDED"]


def test_repeated_issuance_calls_return_same_policy(system, client_h, agent_north_h):
    a = approved_application(system, client_h, agent_north_h)
    result = pay(system, client_h, a["id"])
    pid = result["payment"]["id"]
    token = {"X-Service-Token": "test-internal-token-0123456789"}
    r1 = system.policy.post("/internal/policies/issue", json={"application_id": a["id"], "payment_id": pid}, headers=token)
    r2 = system.policy.post("/internal/policies/issue", json={"application_id": a["id"], "payment_id": pid}, headers=token)
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"] == result["payment"]["policy_id"]
    assert len(system.policy.get("/api/v1/policies", headers=client_h).json()) == 1


def test_webhook_rejects_bad_signature(system, client_h, agent_north_h):
    a = approved_application(system, client_h, agent_north_h)
    p = start_payment(system, client_h, a["id"]).json()
    raw = json.dumps({"event_id": "evt_forged", "sandbox_reference": p["sandbox_reference"], "outcome": "success"}).encode()
    r = system.payment.post("/api/v1/payments/webhook", content=raw, headers={"X-Sandbox-Signature": "0" * 64})
    assert r.status_code == 401
    assert system.payment.get(f"/api/v1/payments/{p['id']}", headers=client_h).json()["status"] == "PENDING"


def test_policy_refuses_issue_without_successful_payment(system, client_h, agent_north_h):
    a = approved_application(system, client_h, agent_north_h)
    p = start_payment(system, client_h, a["id"]).json()  # PENDING
    token = {"X-Service-Token": "test-internal-token-0123456789"}
    r = system.policy.post("/internal/policies/issue", json={"application_id": a["id"], "payment_id": p["id"]}, headers=token)
    assert r.status_code == 409
    assert system.policy.get("/api/v1/policies", headers=client_h).json() == []


def test_issuance_retry_after_policy_service_outage(system, client_h, agent_north_h, monkeypatch):
    from insurance_common import clients

    a = approved_application(system, client_h, agent_north_h)
    p = start_payment(system, client_h, a["id"]).json()

    original = clients.call_service

    def flaky(service, *args, **kwargs):
        if service == "policy":
            raise clients.UpstreamError(503, "policy down")
        return original(service, *args, **kwargs)

    import payment_service.main as pm
    monkeypatch.setattr(pm, "call_service", flaky)
    r = system.payment.post(f"/api/v1/payments/{p['id']}/sandbox/simulate", json={"outcome": "success"}, headers=client_h).json()
    assert r["payment"]["status"] == "SUCCEEDED" and r["issuance"] == "pending_retry"
    assert system.policy.get("/api/v1/policies", headers=client_h).json() == []

    monkeypatch.setattr(pm, "call_service", original)
    r = system.payment.post(f"/api/v1/payments/{p['id']}/retry-issuance", headers=client_h).json()
    assert r["issuance"] == "issued"
    r = system.payment.post(f"/api/v1/payments/{p['id']}/retry-issuance", headers=client_h).json()
    assert r["issuance"] == "issued"
    assert len(system.policy.get("/api/v1/policies", headers=client_h).json()) == 1
