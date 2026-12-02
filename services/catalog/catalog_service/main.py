from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Boolean, Integer, Numeric, String, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from insurance_common.app_factory import build_app
from insurance_common.auth import require_roles, require_service_token
from insurance_common.db import get_db

ILLUSTRATIVE_NOTE = "Illustrative test values only — not a real insurance product or premium."


class Base(DeclarativeBase):
    pass


class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    tier: Mapped[str] = mapped_column(String(20))  # BRONZE / SILVER / GOLD
    summary: Mapped[str] = mapped_column(String(500))
    deductible: Mapped[int] = mapped_column(Integer)
    out_of_pocket_max: Mapped[int] = mapped_column(Integer)
    coinsurance_pct: Mapped[int] = mapped_column(Integer)
    primary_care_copay: Mapped[int] = mapped_column(Integer)
    benefits: Mapped[list] = mapped_column(JSON, default=list)
    base_monthly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


SEED_PLANS = [
    dict(code="DEMO-BRONZE", name="Demo Bronze Saver", tier="BRONZE",
         summary="Lower illustrative monthly cost, higher deductible. Synthetic plan for demos.",
         deductible=6000, out_of_pocket_max=9000, coinsurance_pct=40, primary_care_copay=50,
         benefits=["Preventive care visits", "Generic prescriptions", "Emergency care"],
         base_monthly_rate=Decimal("180.00")),
    dict(code="DEMO-SILVER", name="Demo Silver Balance", tier="SILVER",
         summary="Balanced illustrative cost-sharing. Synthetic plan for demos.",
         deductible=3000, out_of_pocket_max=7000, coinsurance_pct=30, primary_care_copay=30,
         benefits=["Preventive care visits", "Generic & preferred prescriptions", "Emergency care", "Telehealth"],
         base_monthly_rate=Decimal("260.00")),
    dict(code="DEMO-GOLD", name="Demo Gold Plus", tier="GOLD",
         summary="Higher illustrative monthly cost, lower deductible. Synthetic plan for demos.",
         deductible=1000, out_of_pocket_max=5000, coinsurance_pct=20, primary_care_copay=15,
         benefits=["Preventive care visits", "All tier prescriptions", "Emergency care", "Telehealth", "Specialist visits"],
         base_monthly_rate=Decimal("360.00")),
]


def seed(db: Session) -> None:
    if db.scalar(select(Plan).limit(1)) is None:
        for p in SEED_PLANS:
            db.add(Plan(**p))
        db.commit()


class PlanIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern="^[A-Z0-9-]+$")
    name: str = Field(min_length=2, max_length=120)
    tier: str = Field(pattern="^(BRONZE|SILVER|GOLD)$")
    summary: str = Field(max_length=500)
    deductible: int = Field(ge=0, le=100000)
    out_of_pocket_max: int = Field(ge=0, le=100000)
    coinsurance_pct: int = Field(ge=0, le=100)
    primary_care_copay: int = Field(ge=0, le=1000)
    benefits: list[str] = Field(default_factory=list, max_length=20)
    base_monthly_rate: Decimal = Field(gt=0, le=10000)


class PlanOut(PlanIn):
    id: int
    active: bool
    illustrative_note: str = ILLUSTRATIVE_NOTE


def _out(p: Plan) -> PlanOut:
    return PlanOut(
        id=p.id, code=p.code, name=p.name, tier=p.tier, summary=p.summary, deductible=p.deductible,
        out_of_pocket_max=p.out_of_pocket_max, coinsurance_pct=p.coinsurance_pct,
        primary_care_copay=p.primary_care_copay, benefits=list(p.benefits or []),
        base_monthly_rate=p.base_monthly_rate, active=p.active,
    )


router = APIRouter(prefix="/api/v1/plans", tags=["plans"])
admin_only = require_roles("admin")


@router.get("", response_model=list[PlanOut])
def list_plans(include_inactive: bool = False, db: Session = Depends(get_db)):
    q = select(Plan).order_by(Plan.base_monthly_rate)
    if not include_inactive:
        q = q.where(Plan.active.is_(True))
    return [_out(p) for p in db.scalars(q)]


@router.get("/{plan_id}", response_model=PlanOut)
def get_plan(plan_id: int, db: Session = Depends(get_db)):
    p = db.get(Plan, plan_id)
    if not p:
        raise HTTPException(404, "Plan not found")
    return _out(p)


@router.post("", response_model=PlanOut, status_code=201, dependencies=[Depends(admin_only)])
def create_plan(body: PlanIn, db: Session = Depends(get_db)):
    p = Plan(**body.model_dump(), active=True)
    db.add(p)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Plan code already exists")
    return _out(p)


@router.put("/{plan_id}", response_model=PlanOut, dependencies=[Depends(admin_only)])
def update_plan(plan_id: int, body: PlanIn, db: Session = Depends(get_db)):
    p = db.get(Plan, plan_id)
    if not p:
        raise HTTPException(404, "Plan not found")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Plan code already exists")
    return _out(p)


@router.post("/{plan_id}/retire", response_model=PlanOut, dependencies=[Depends(admin_only)])
def retire_plan(plan_id: int, db: Session = Depends(get_db)):
    p = db.get(Plan, plan_id)
    if not p:
        raise HTTPException(404, "Plan not found")
    p.active = False
    db.commit()
    return _out(p)


internal = APIRouter(prefix="/internal/plans", tags=["internal"], dependencies=[Depends(require_service_token)])


@internal.get("", response_model=list[PlanOut])
def internal_list_plans(db: Session = Depends(get_db)):
    return [_out(p) for p in db.scalars(select(Plan).order_by(Plan.base_monthly_rate))]


@internal.get("/{plan_id}", response_model=PlanOut)
def internal_get_plan(plan_id: int, db: Session = Depends(get_db)):
    return get_plan(plan_id, db)


def create_app(database_url: str | None = None):
    return build_app("catalog", Base, [router, internal], database_url, seed)


app = create_app()
