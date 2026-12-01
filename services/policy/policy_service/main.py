"""Policy service — issues a (demo) policy only when BOTH conditions hold:

1. the Application service reports a staff demo decision of APPROVED, and
2. the Payment service reports a SUCCEEDED sandbox payment for that application.

It never trusts the caller's payload; it re-checks both with the owning services.
"""

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import Date, DateTime, Integer, Numeric, String, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from insurance_common.app_factory import build_app
from insurance_common.auth import CurrentUser, current_user, require_service_token
from insurance_common.clients import call_service, get_json_or_404
from insurance_common.db import get_db


class Base(DeclarativeBase):
    pass


class Policy(Base):
    __tablename__ = "policies"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    policy_number: Mapped[str] = mapped_column(String(40), unique=True)
    application_id: Mapped[int] = mapped_column(Integer, unique=True)  # one policy per application
    payment_id: Mapped[str] = mapped_column(String(36), unique=True)
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    region: Mapped[str] = mapped_column(String(20))
    plan_id: Mapped[int] = mapped_column(Integer)
    plan_name: Mapped[str] = mapped_column(String(120))
    coverage: Mapped[str] = mapped_column(String(40))
    insured_name: Mapped[str] = mapped_column(String(120))
    monthly_premium: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    effective_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class IssueIn(BaseModel):
    application_id: int
    payment_id: str


class PolicyOut(BaseModel):
    id: int
    policy_number: str
    application_id: int
    payment_id: str
    owner_id: int
    region: str
    plan_id: int
    plan_name: str
    coverage: str
    insured_name: str
    monthly_premium: Decimal
    status: str
    effective_date: date
    end_date: date
    issued_at: datetime
    demo: bool = True
    notice: str = "DEMO POLICY — synthetic, provides no real insurance coverage."


def _out(p: Policy) -> PolicyOut:
    return PolicyOut.model_validate(p, from_attributes=True)


def _mark_application_issued(p: Policy) -> None:
    # Idempotent on the Application side; failures are retried on the next issuance call.
    call_service("application", "POST", f"/internal/applications/{p.application_id}/status",
                 json={"status": "ISSUED", "actor": "policy-service", "note": f"Policy {p.policy_number} issued"})


internal = APIRouter(prefix="/internal/policies", tags=["internal"], dependencies=[Depends(require_service_token)])


@internal.post("/issue", response_model=PolicyOut)
def issue(body: IssueIn, db: Session = Depends(get_db)):
    existing = db.scalar(select(Policy).where(Policy.application_id == body.application_id))
    if existing:
        _mark_application_issued(existing)
        return existing_response(existing)

    payment = get_json_or_404("payment", f"/internal/payments/{body.payment_id}", "Payment not found")
    if payment["status"] != "SUCCEEDED" or payment["application_id"] != body.application_id:
        raise HTTPException(409, "Payment not confirmed for this application")

    app = get_json_or_404("application", f"/internal/applications/{body.application_id}", "Application not found")
    if app["status"] not in ("APPROVED", "ISSUED"):
        raise HTTPException(409, "Application has no APPROVED demo decision")
    if app["owner_id"] != payment["owner_id"] or Decimal(str(app["monthly_premium"])) != Decimal(str(payment["amount"])):
        raise HTTPException(409, "Payment does not match application")

    today = datetime.now(timezone.utc).date()
    p = Policy(
        policy_number=f"DEMO-POL-{uuid.uuid4().hex[:10].upper()}", application_id=app["id"],
        payment_id=payment["id"], owner_id=app["owner_id"], region=app["region"], plan_id=app["plan_id"],
        plan_name=app["plan_name"], coverage=app["coverage"], insured_name=app["applicant_full_name"],
        monthly_premium=Decimal(str(app["monthly_premium"])), status="ACTIVE",
        effective_date=today, end_date=today + timedelta(days=364),
    )
    db.add(p)
    try:
        db.commit()
    except IntegrityError:  # concurrent issuance for the same application
        db.rollback()
        p = db.scalar(select(Policy).where(Policy.application_id == body.application_id))
        if not p:
            raise HTTPException(409, "Conflicting issuance")
        return existing_response(p)
    _mark_application_issued(p)
    return JSONResponse(_out(p).model_dump(mode="json"), status_code=201)


def existing_response(p: Policy) -> JSONResponse:
    return JSONResponse(_out(p).model_dump(mode="json"), status_code=200)


@internal.get("/{policy_id}", response_model=PolicyOut)
def internal_get(policy_id: int, db: Session = Depends(get_db)):
    p = db.get(Policy, policy_id)
    if not p:
        raise HTTPException(404, "Policy not found")
    return _out(p)


router = APIRouter(prefix="/api/v1/policies", tags=["policies"])


def _visible(user: CurrentUser, p: Policy) -> bool:
    return p.owner_id == user.id if user.role == "client" else user.can_see_region(p.region)


@router.get("", response_model=list[PolicyOut])
def list_policies(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Policy).order_by(Policy.id.desc())
    if user.role == "client":
        q = q.where(Policy.owner_id == user.id)
    elif user.role == "agent":
        q = q.where(Policy.region == user.region)
    return [_out(p) for p in db.scalars(q)]


@router.get("/{policy_id}", response_model=PolicyOut)
def get_policy(policy_id: int, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Policy, policy_id)
    if not p or not _visible(user, p):
        raise HTTPException(404, "Policy not found")
    return _out(p)


def create_app(database_url: str | None = None):
    return build_app("policy", Base, [internal, router], database_url)


app = create_app()
