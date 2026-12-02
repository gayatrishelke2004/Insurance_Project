"""Illustrative rating factors (admin-editable) and the staff premium calculator."""

from decimal import Decimal

from helpers import quote


def _factors(system):
    return {(f["category"], f["key"]): f for f in system.quote.get("/api/v1/rating-factors").json()}


def test_factors_are_seeded_and_public(system):
    f = _factors(system)
    assert len(f) == 12
    assert Decimal(f[("REGION", "WEST")]["factor"]) == Decimal("1.12")
    assert f[("AGE_BAND", "30-39")]["min_age"] == 30


def test_only_admin_can_edit_factors(system, client_h, agent_north_h, admin_h):
    west = _factors(system)[("REGION", "WEST")]
    body = {"factors": [{"id": west["id"], "factor": "1.500"}], "demo_acknowledged": True}
    assert system.quote.put("/api/v1/rating-factors", json=body).status_code == 401
    assert system.quote.put("/api/v1/rating-factors", json=body, headers=client_h).status_code == 403
    assert system.quote.put("/api/v1/rating-factors", json=body, headers=agent_north_h).status_code == 403
    r = system.quote.put("/api/v1/rating-factors", json=body, headers=admin_h)
    assert r.status_code == 200
    updated = _factors(system)[("REGION", "WEST")]
    assert Decimal(updated["factor"]) == Decimal("1.5") and updated["updated_by"].startswith("admin")


def test_factor_validation(system, admin_h):
    west = _factors(system)[("REGION", "WEST")]
    for bad in ("0", "9.99", "-1"):
        r = system.quote.put("/api/v1/rating-factors", headers=admin_h,
                             json={"factors": [{"id": west["id"], "factor": bad}], "demo_acknowledged": True})
        assert r.status_code == 422, bad
    r = system.quote.put("/api/v1/rating-factors", headers=admin_h,
                         json={"factors": [{"id": west["id"], "factor": "1.2"}], "demo_acknowledged": False})
    assert r.status_code == 422
    r = system.quote.put("/api/v1/rating-factors", headers=admin_h,
                         json={"factors": [{"id": 9999, "factor": "1.2"}], "demo_acknowledged": True})
    assert r.status_code == 404


def test_new_factor_changes_new_quotes_not_old_ones(system, client_h, admin_h):
    before = quote(system, client_h, plan_id=1, age=25, region="NORTH")  # 180 × 1 × 1 × 1
    assert Decimal(before["monthly_premium"]) == Decimal("180.00")
    north = _factors(system)[("REGION", "NORTH")]
    system.quote.put("/api/v1/rating-factors", headers=admin_h,
                     json={"factors": [{"id": north["id"], "factor": "1.25"}], "demo_acknowledged": True})
    after = quote(system, client_h, plan_id=1, age=25, region="NORTH")
    assert Decimal(after["monthly_premium"]) == Decimal("225.00")
    # Existing quotes keep the premium they were issued with
    assert Decimal(system.quote.get(f"/api/v1/quotes/{before['id']}").json()["monthly_premium"]) == Decimal("180.00")


def test_staff_premium_preview(system, client_h, agent_north_h):
    body = {"age": 45, "coverage": "FAMILY", "region": "EAST"}
    assert system.quote.post("/api/v1/quotes/preview", json=body, headers=client_h).status_code == 403
    rows = system.quote.post("/api/v1/quotes/preview", json=body, headers=agent_north_h).json()
    assert [r["plan_name"] for r in rows] == ["Demo Bronze Saver", "Demo Silver Balance", "Demo Gold Plus"]
    bronze = rows[0]
    # 180 × 1.35 × 2.60 × 1.08 = 682.344 → 682.34
    assert Decimal(bronze["monthly_premium"]) == Decimal("682.34")
    assert Decimal(bronze["annual_premium"]) == Decimal("8188.08")
    assert all(r["illustrative"] for r in rows)
