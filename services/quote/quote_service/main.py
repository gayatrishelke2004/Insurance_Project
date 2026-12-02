import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import JSON, DateTime, Integer, Numeric, String, UniqueConstraint, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from insurance_common.app_factory import build_app
from insurance_common.auth import STAFF_ROLES, CurrentUser, optional_user, require_roles, require_service_token
from insurance_common.clients import call_service, get_json_or_404
from insurance_common.db import get_db

from .rating import (
    COVERAGE_KEYS, DEFAULT_FACTORS, MAX_AGE, MAX_FACTOR, MIN_AGE, MIN_FACTOR, REGION_KEYS, FactorTable,
    illustrative_premium,
)

QUOTE_VALID_DAYS = 30
DISCLAIMER = (
    "ILLUSTRATIVE ESTIMATE ONLY. This is a demo using invented test rates. "
    "It is not an offer of insurance and not a real premium."
)


class Base(DeclarativeBase):
    pass


class Quote(Base):
    __tablename__ = "quotes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    plan_id: Mapped[int] = mapped_column(Integer)
    plan_snapshot: Mapped[dict] = mapped_column(JSON)
    age: Mapped[int] = mapped_column(Integer)
    coverage: Mapped[str] = mapped_column(String(40))
    region: Mapped[str] = mapped_column(String(20))
    monthly_premium: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    breakdown: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RatingFactor(Base):
    """Illustrative test factor owned by the Quote service (editable by admins)."""

    __tablename__ = "rating_factors"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(20))  # AGE_BAND | COVERAGE | REGION
    key: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(80))
    factor: Mapped[Decimal] = mapped_column(Numeric(6, 3))
    min_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    updated_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("category", "key", name="uq_rating_factor"),)


def seed(db: Session) -> None:
    if db.scalar(select(RatingFactor).limit(1)) is None:
        for c, k, label, f, lo, hi, order in DEFAULT_FACTORS:
            db.add(RatingFactor(category=c, key=k, label=label, factor=f, min_age=lo, max_age=hi, sort_order=order))
        db.commit()


def load_table(db: Session) -> FactorTable:
    rows = db.scalars(select(RatingFactor)).all()
    return FactorTable([(r.category, r.key, Decimal(r.factor), r.min_age, r.max_age) for r in rows])


class QuoteIn(BaseModel):
    plan_id: int
    age: int = Field(ge=MIN_AGE, le=MAX_AGE)
    coverage: str = Field(pattern="^(" + "|".join(COVERAGE_KEYS) + ")$")
    region: str = Field(pattern="^(" + "|".join(REGION_KEYS) + ")$")


class PreviewIn(BaseModel):
    age: int = Field(ge=MIN_AGE, le=MAX_AGE)
    coverage: str = Field(pattern="^(" + "|".join(COVERAGE_KEYS) + ")$")
    region: str = Field(pattern="^(" + "|".join(REGION_KEYS) + ")$")


class FactorOut(BaseModel):
    id: int
    category: str
    key: str
    label: str
    factor: Decimal
    min_age: int | None
    max_age: int | None
    updated_by: str | None
    updated_at: datetime | None


class FactorUpdate(BaseModel):
    id: int
    factor: Decimal = Field(ge=MIN_FACTOR, le=MAX_FACTOR, decimal_places=3)


class FactorsUpdateIn(BaseModel):
    factors: list[FactorUpdate] = Field(min_length=1, max_length=50)
    demo_acknowledged: bool = Field(description="Admin confirms these are illustrative test values")


class PreviewOut(BaseModel):
    plan_id: int
    plan_name: str
    age: int
    coverage: str
    region: str
    monthly_premium: Decimal
    annual_premium: Decimal
    breakdown: dict
    illustrative: bool = True
    disclaimer: str = DISCLAIMER


class QuoteOut(BaseModel):
    id: str
    owner_id: int | None
    plan_id: int
    plan_name: str
    plan_snapshot: dict
    age: int
    coverage: str
    region: str
    monthly_premium: Decimal
    currency: str = "USD (demo)"
    breakdown: dict
    created_at: datetime
    expires_at: datetime
    expired: bool
    illustrative: bool = True
    disclaimer: str = DISCLAIMER


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _out(q: Quote) -> QuoteOut:
    return QuoteOut(
        id=q.id, owner_id=q.owner_id, plan_id=q.plan_id, plan_name=q.plan_snapshot.get("name", ""),
        plan_snapshot=q.plan_snapshot, age=q.age, coverage=q.coverage, region=q.region,
        monthly_premium=q.monthly_premium, breakdown=q.breakdown, created_at=_aware(q.created_at),
        expires_at=_aware(q.expires_at), expired=_aware(q.expires_at) < datetime.now(timezone.utc),
    )


router = APIRouter(prefix="/api/v1/quotes", tags=["quotes"])
factors_router = APIRouter(prefix="/api/v1/rating-factors", tags=["rating factors (illustrative)"])


def _factor_out(r: RatingFactor) -> FactorOut:
    return FactorOut.model_validate(r, from_attributes=True)


@factors_router.get("", response_model=list[FactorOut])
def list_factors(db: Session = Depends(get_db)):
    """Public: the illustrative factors are shown to clients for transparency."""
    rows = db.scalars(select(RatingFactor).order_by(RatingFactor.category, RatingFactor.sort_order))
    return [_factor_out(r) for r in rows]


@factors_router.put("", response_model=list[FactorOut])
def update_factors(body: FactorsUpdateIn, user: CurrentUser = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    if not body.demo_acknowledged:
        raise HTTPException(422, "Confirm these are illustrative test values before saving")
    ids = [f.id for f in body.factors]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Each factor may appear only once")
    rows = {r.id: r for r in db.scalars(select(RatingFactor).where(RatingFactor.id.in_(ids)))}
    missing = set(ids) - rows.keys()
    if missing:
        raise HTTPException(404, f"Unknown factor id(s): {sorted(missing)}")
    now = datetime.now(timezone.utc)
    for f in body.factors:
        r = rows[f.id]
        if Decimal(r.factor) != f.factor:
            r.factor = f.factor
            r.updated_by = f"{user.role}:{user.name or user.id}"
            r.updated_at = now
    db.commit()
    return list_factors(db)


@router.post("", response_model=QuoteOut, status_code=201)
def create_quote(body: QuoteIn, user: CurrentUser | None = Depends(optional_user), db: Session = Depends(get_db)):
    plan = get_json_or_404("catalog", f"/internal/plans/{body.plan_id}", "Plan not found")
    if not plan.get("active"):
        raise HTTPException(422, "Plan is not available")
    premium, breakdown = illustrative_premium(
        Decimal(str(plan["base_monthly_rate"])), body.age, body.coverage, body.region, load_table(db)
    )
    now = datetime.now(timezone.utc)
    snapshot = {k: plan[k] for k in ("id", "code", "name", "tier", "deductible", "out_of_pocket_max", "coinsurance_pct")}
    q = Quote(
        owner_id=user.id if user and user.role == "client" else None,
        plan_id=body.plan_id, plan_snapshot=snapshot, age=body.age, coverage=body.coverage,
        region=body.region, monthly_premium=premium, breakdown=breakdown,
        created_at=now, expires_at=now + timedelta(days=QUOTE_VALID_DAYS),
    )
    db.add(q)
    db.commit()
    return _out(q)


@router.post("/preview", response_model=list[PreviewOut])
def preview(body: PreviewIn, user: CurrentUser = Depends(require_roles(*STAFF_ROLES)), db: Session = Depends(get_db)):
    """Staff pricing calculator: illustrative premium for every active plan. Nothing is stored."""
    age, coverage, region = body.age, body.coverage, body.region
    resp = call_service("catalog", "GET", "/internal/plans")
    if resp.status_code >= 400:
        raise HTTPException(502, "catalog service error")
    table = load_table(db)
    out = []
    for plan in resp.json():
        if not plan.get("active"):
            continue
        premium, breakdown = illustrative_premium(Decimal(str(plan["base_monthly_rate"])), age, coverage, region, table)
        out.append(PreviewOut(plan_id=plan["id"], plan_name=plan["name"], age=age, coverage=coverage, region=region,
                              monthly_premium=premium, annual_premium=premium * 12, breakdown=breakdown))
    return out


@router.get("/{quote_id}", response_model=QuoteOut)
def get_quote(quote_id: str, db: Session = Depends(get_db)):
    q = db.get(Quote, quote_id)
    if not q:
        raise HTTPException(404, "Quote not found")
    return _out(q)


internal = APIRouter(prefix="/internal/quotes", tags=["internal"], dependencies=[Depends(require_service_token)])


@internal.get("/{quote_id}", response_model=QuoteOut)
def internal_get_quote(quote_id: str, db: Session = Depends(get_db)):
    return get_quote(quote_id, db)


def create_app(database_url: str | None = None):
    return build_app("quote", Base, [router, factors_router, internal], database_url, seed)


app = create_app()
