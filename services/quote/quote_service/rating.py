"""ILLUSTRATIVE rating rules — fixed test values for the demo.

These factors are invented for demonstration purposes. They are not actuarial,
not filed with any regulator, and must never be used to price real insurance.
No health information is used.
"""

from decimal import ROUND_HALF_UP, Decimal

AGE_BANDS = [  # (min_age, max_age, factor)
    (18, 29, Decimal("1.00")),
    (30, 39, Decimal("1.15")),
    (40, 49, Decimal("1.35")),
    (50, 59, Decimal("1.70")),
    (60, 64, Decimal("2.10")),
]
COVERAGE_FACTORS = {
    "INDIVIDUAL": Decimal("1.00"),
    "INDIVIDUAL_PLUS_SPOUSE": Decimal("1.90"),
    "FAMILY": Decimal("2.60"),
}
REGION_FACTORS = {
    "NORTH": Decimal("1.00"),
    "SOUTH": Decimal("0.95"),
    "EAST": Decimal("1.08"),
    "WEST": Decimal("1.12"),
}
MIN_AGE, MAX_AGE = 18, 64


def age_factor(age: int) -> Decimal:
    for lo, hi, f in AGE_BANDS:
        if lo <= age <= hi:
            return f
    raise ValueError(f"Demo quotes support ages {MIN_AGE}-{MAX_AGE}")


def illustrative_premium(base_rate: Decimal, age: int, coverage: str, region: str) -> tuple[Decimal, dict]:
    af = age_factor(age)
    cf = COVERAGE_FACTORS[coverage]
    rf = REGION_FACTORS[region]
    premium = (Decimal(base_rate) * af * cf * rf).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    breakdown = {
        "base_monthly_rate": str(Decimal(base_rate).quantize(Decimal("0.01"))),
        "age_factor": str(af),
        "coverage_factor": str(cf),
        "region_factor": str(rf),
        "formula": "base × age × coverage × region (illustrative test factors)",
    }
    return premium, breakdown
