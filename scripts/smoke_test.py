"""End-to-end smoke test against RUNNING services (Docker Compose or run_local.py).

    python scripts/smoke_test.py                              # via frontend proxy http://localhost:8080
    python scripts/smoke_test.py --base http://localhost:5173 # via Vite dev proxy
    python scripts/smoke_test.py --direct                     # straight to ports 8001-8008

Walks the whole demo journey with synthetic data and exits non-zero on failure.
"""

import argparse
import sys
import uuid
from datetime import date

import httpx

SERVICES = ["identity", "catalog", "quote", "application", "underwriting", "payment", "policy", "claims"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8080")
    ap.add_argument("--direct", action="store_true")
    args = ap.parse_args()

    def url(svc: str, path: str) -> str:
        if args.direct:
            return f"http://127.0.0.1:{8001 + SERVICES.index(svc)}/api/v1{path}"
        return f"{args.base}/svc/{svc}/api/v1{path}"

    c = httpx.Client(timeout=20)

    def call(method, svc, path, headers=None, expect=(200, 201), **kw):
        r = c.request(method, url(svc, path), headers=headers, **kw)
        if r.status_code not in expect:
            raise SystemExit(f"FAIL {method} {svc}{path}: {r.status_code} {r.text}")
        return r.json()

    def login(email, pw):
        return {"Authorization": "Bearer " + call("POST", "identity", "/auth/login", json={"email": email, "password": pw})["access_token"]}

    client = login("client@demo.test", "DemoClient123!")
    agent = login("agent.north@demo.test", "DemoAgent123!")
    print("✓ logged in client and agent")

    plans = call("GET", "catalog", "/plans")
    assert len(plans) >= 2
    print(f"✓ {len(plans)} synthetic plans available to compare")

    q = call("POST", "quote", "/quotes", headers=client, json={"plan_id": plans[0]["id"], "age": 33, "coverage": "INDIVIDUAL", "region": "NORTH"})
    assert q["illustrative"]
    print(f"✓ illustrative quote {q['monthly_premium']} ({q['disclaimer'][:40]}…)")

    a = call("POST", "application", "/applications", headers=client, json={
        "quote_id": q["id"], "applicant_full_name": "Smoke Test (synthetic)", "applicant_date_of_birth": "1991-02-03",
        "contact_email": "smoke@demo.test", "synthetic_data_confirmed": True})
    print(f"✓ application #{a['id']} {a['status']}")

    call("POST", "underwriting", f"/reviews/{a['id']}/start", headers=agent)
    a = call("POST", "underwriting", f"/reviews/{a['id']}/decision", headers=agent,
             json={"decision": "APPROVED", "note": "smoke test", "demo_acknowledged": True})
    print(f"✓ staff demo decision → {a['status']}")

    key = f"smoke-{uuid.uuid4().hex}"
    p1 = call("POST", "payment", "/payments", headers={**client, "Idempotency-Key": key}, json={"application_id": a["id"]})
    p2 = call("POST", "payment", "/payments", headers={**client, "Idempotency-Key": key}, json={"application_id": a["id"]})
    assert p1["id"] == p2["id"]
    fail = call("POST", "payment", f"/payments/{p1['id']}/sandbox/simulate", headers=client, json={"outcome": "failure"})
    assert fail["payment"]["status"] == "FAILED"
    print("✓ idempotent checkout; simulated decline handled")

    p3 = call("POST", "payment", "/payments", headers={**client, "Idempotency-Key": f"smoke-{uuid.uuid4().hex}"}, json={"application_id": a["id"]})
    ok = call("POST", "payment", f"/payments/{p3['id']}/sandbox/simulate", headers=client, json={"outcome": "success"})
    assert ok["payment"]["status"] == "SUCCEEDED" and ok["issuance"] == "issued", ok
    again = call("POST", "payment", f"/payments/{p3['id']}/sandbox/simulate", headers=client, json={"outcome": "success"})
    assert again["result"] == "already_final"
    print("✓ sandbox payment succeeded; repeat ignored")

    pols = [p for p in call("GET", "policy", "/policies", headers=client) if p["application_id"] == a["id"]]
    assert len(pols) == 1
    assert call("GET", "application", f"/applications/{a['id']}", headers=client)["status"] == "ISSUED"
    print(f"✓ exactly one policy issued: {pols[0]['policy_number']}")

    claim = call("POST", "claims", "/claims", headers=client, json={
        "policy_id": pols[0]["id"], "service_date": date.today().isoformat(), "provider_name": "Smoke Clinic",
        "description": "Synthetic check-up", "amount_claimed": "80.00", "synthetic_data_confirmed": True})
    call("POST", "claims", f"/claims/{claim['id']}/status", headers=agent, json={"status": "IN_REVIEW", "note": "smoke"})
    assert call("GET", "claims", f"/claims/{claim['id']}", headers=client)["status"] == "IN_REVIEW"
    print(f"✓ claim {claim['claim_number']} submitted and tracked")

    if not args.direct:
        r = c.get(f"{args.base}/svc/application/internal/applications/{a['id']}")
        leaked = r.status_code == 200 and r.headers.get("content-type", "").startswith("application/json")
        assert not leaked, "internal endpoint must not be reachable through the proxy"
        print("✓ internal endpoints are not exposed through the proxy")

    print("SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
