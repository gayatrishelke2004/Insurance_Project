import uuid
from datetime import date


def quote(system, headers, plan_id=1, age=35, coverage="INDIVIDUAL", region="NORTH"):
    r = system.quote.post("/api/v1/quotes", json={"plan_id": plan_id, "age": age, "coverage": coverage, "region": region}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def apply(system, headers, quote_id):
    r = system.application.post("/api/v1/applications", headers=headers, json={
        "quote_id": quote_id,
        "applicant_full_name": "Test Person (synthetic)",
        "applicant_date_of_birth": "1990-01-01",
        "contact_email": "synthetic@demo.test",
        "synthetic_data_confirmed": True,
    })
    assert r.status_code == 201, r.text
    return r.json()


def approve(system, staff_headers, app_id):
    r = system.underwriting.post(f"/api/v1/reviews/{app_id}/start", headers=staff_headers)
    assert r.status_code == 200, r.text
    r = system.underwriting.post(f"/api/v1/reviews/{app_id}/decision", headers=staff_headers,
                                 json={"decision": "APPROVED", "note": "Demo approval", "demo_acknowledged": True})
    assert r.status_code == 200, r.text
    return r.json()


def approved_application(system, client_h, staff_h, region="NORTH"):
    q = quote(system, client_h, region=region)
    a = apply(system, client_h, q["id"])
    approve(system, staff_h, a["id"])
    return a


def start_payment(system, headers, app_id, key=None):
    return system.payment.post("/api/v1/payments", json={"application_id": app_id},
                               headers={**headers, "Idempotency-Key": key or f"key-{uuid.uuid4().hex}"})


def pay(system, headers, app_id, outcome="success"):
    r = start_payment(system, headers, app_id)
    assert r.status_code in (200, 201), r.text
    pid = r.json()["id"]
    r = system.payment.post(f"/api/v1/payments/{pid}/sandbox/simulate", json={"outcome": outcome}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def today_iso():
    return date.today().isoformat()
