"""ILLUSTRATIVE rating rules — test values for the demo.

These factors are invented for demonstration purposes. They are not actuarial,
not filed with any regulator, and must never be used to price real insurance.
No health information is used.

The default factors below are seeded into the Quote service's own database
(table ``rating_factors``); admins can adjust the values from the staff console.
Band boundaries, coverage types and regions are fixed for the MVP.
"""

from decimal import ROUND_HALF_UP, Decimal

MIN_AGE, MAX_AGE = 18, 64
MIN_FACTOR, MAX_FACTOR = Decimal("0.10"), Decimal("5.00")

# (category, key, label, factor, min_age, max_age, sort_order)
DEFAULT_FACTORS = [
    ("AGE_BAND", "18-29", "Age 18–29", Decimal("1.00"), 18, 29, 1),
    ("AGE_BAND", "30-39", "Age 30–39", Decimal("1.15"), 30, 39, 2),
    ("AGE_BAND", "40-49", "Age 40–49", Decimal("1.35"), 40, 49, 3),
    ("AGE_BAND", "50-59", "Age 50–59", Decimal("1.70"), 50, 59, 4),
    ("AGE_BAND", "60-64", "Age 60–64", Decimal("2.10"), 60, 64, 5),
    ("COVERAGE", "INDIVIDUAL", "Just me", Decimal("1.00"), None, None, 1),
    ("COVERAGE", "INDIVIDUAL_PLUS_SPOUSE", "Me + partner", Decimal("1.90"), None, None, 2),
    ("COVERAGE", "FAMILY", "Family", Decimal("2.60"), None, None, 3),
    ("REGION", "NORTH", "North", Decimal("1.00"), None, None, 1),
    ("REGION", "SOUTH", "South", Decimal("0.95"), None, None, 2),
    ("REGION", "EAST", "East", Decimal("1.08"), None, None, 3),
    ("REGION", "WEST", "West", Decimal("1.12"), None, None, 4),
]

COVERAGE_KEYS = tuple(k for c, k, *_ in DEFAULT_FACTORS if c == "COVERAGE")
REGION_KEYS = tuple(k for c, k, *_ in DEFAULT_FACTORS if c == "REGION")


class FactorTable:
    """Snapshot of the current factors, read from the database for one calculation."""

    def __init__(self, rows: list[tuple[str, str, Decimal, int | None, int | None]]):
        self.age_bands = sorted((lo, hi, f) for c, _, f, lo, hi in rows if c == "AGE_BAND")
        self.coverage = {k: f for c, k, f, *_ in rows if c == "COVERAGE"}
        self.region = {k: f for c, k, f, *_ in rows if c == "REGION"}

    def age_factor(self, age: int) -> Decimal:
        for lo, hi, f in self.age_bands:
            if lo <= age <= hi:
                return f
        raise ValueError(f"Demo quotes support ages {MIN_AGE}-{MAX_AGE}")


def default_table() -> FactorTable:
    return FactorTable([(c, k, f, lo, hi) for c, k, _, f, lo, hi, _ in DEFAULT_FACTORS])


def illustrative_premium(base_rate: Decimal, age: int, coverage: str, region: str, table: FactorTable | None = None) -> tuple[Decimal, dict]:
    t = table or default_table()
    af = t.age_factor(age)
    cf = t.coverage[coverage]
    rf = t.region[region]
    premium = (Decimal(base_rate) * af * cf * rf).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    breakdown = {
        "base_monthly_rate": str(Decimal(base_rate).quantize(Decimal("0.01"))),
        "age_factor": str(af),
        "coverage_factor": str(cf),
        "region_factor": str(rf),
        "formula": "base × age × coverage × region (illustrative test factors)",
    }
    return premium, breakdown
