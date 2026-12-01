import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import JSON, DateTime, Integer, Numeric, String
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from insurance_common.app_factory import build_app
from insurance_common.auth import CurrentUser, optional_user, require_service_token
from insurance_common.clients import get_json_or_404
from insurance_common.db import get_db

from .rating import COVERAGE_FACTORS, MAX_AGE, MIN_AGE, REGION_FACTORS, illustrative_premium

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


class QuoteIn(BaseModel):
    plan_id: int
    age: int = Field(ge=MIN_AGE, le=MAX_AGE)
    coverage: str = Field(pattern="^(" + "|".join(COVERAGE_FACTORS) + ")$")
    region: str = Field(pattern="^(" + "|".join(REGION_FACTORS) + ")$")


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


@router.post("", response_model=QuoteOut, status_code=201)
def create_quote(body: QuoteIn, user: CurrentUser | None = Depends(optional_user), db: Session = Depends(get_db)):
    plan = get_json_or_404("catalog", f"/internal/plans/{body.plan_id}", "Plan not found")
    if not plan.get("active"):
        raise HTTPException(422, "Plan is not available")
    premium, breakdown = illustrative_premium(Decimal(str(plan["base_monthly_rate"])), body.age, body.coverage, body.region)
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
    return build_app("quote", Base, [router, internal], database_url)


app = create_app()
