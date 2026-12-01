"""Claims service — synthetic claims; status changes are explicit staff demo actions.

There is no automated adjudication or medical decision logic.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Date, DateTime, Integer, Numeric, String, Text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from insurance_common.app_factory import build_app
from insurance_common.auth import STAFF_ROLES, CurrentUser, current_user, require_roles
from insurance_common.clients import get_json_or_404
from insurance_common.db import get_db

TRANSITIONS = {
    "SUBMITTED": {"IN_REVIEW"},
    "IN_REVIEW": {"INFO_REQUESTED", "APPROVED_DEMO", "DENIED_DEMO"},
    "INFO_REQUESTED": {"IN_REVIEW"},
    "APPROVED_DEMO": set(),
    "DENIED_DEMO": set(),
}


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Claim(Base):
    __tablename__ = "claims"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=True)
    policy_id: Mapped[int] = mapped_column(Integer, index=True)
    policy_number: Mapped[str] = mapped_column(String(40))
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    region: Mapped[str] = mapped_column(String(20), index=True)
    service_date: Mapped[date] = mapped_column(Date)
    provider_name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    amount_claimed: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20), default="SUBMITTED")
    history: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ClaimIn(BaseModel):
    policy_id: int
    service_date: date
    provider_name: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=3, max_length=1000, description="Synthetic description — no real health details")
    amount_claimed: Decimal = Field(gt=0, le=100000)
    synthetic_data_confirmed: bool


class StatusIn(BaseModel):
    status: str = Field(pattern="^(" + "|".join(TRANSITIONS) + ")$")
    note: str = Field(min_length=1, max_length=2000)


class ClaimOut(BaseModel):
    id: int
    claim_number: str | None
    policy_id: int
    policy_number: str
    owner_id: int
    region: str
    service_date: date
    provider_name: str
    description: str
    amount_claimed: Decimal
    status: str
    history: list
    created_at: datetime
    updated_at: datetime


def _out(c: Claim) -> ClaimOut:
    return ClaimOut.model_validate(c, from_attributes=True)


def _visible(user: CurrentUser, c: Claim) -> bool:
    return c.owner_id == user.id if user.role == "client" else user.can_see_region(c.region)


router = APIRouter(prefix="/api/v1/claims", tags=["claims"])


@router.post("", response_model=ClaimOut, status_code=201)
def submit_claim(body: ClaimIn, user: CurrentUser = Depends(require_roles("client")), db: Session = Depends(get_db)):
    if not body.synthetic_data_confirmed:
        raise HTTPException(422, "Please confirm the claim contains synthetic demo data only")
    policy = get_json_or_404("policy", f"/internal/policies/{body.policy_id}", "Policy not found")
    if policy["owner_id"] != user.id:
        raise HTTPException(404, "Policy not found")
    if policy["status"] != "ACTIVE":
        raise HTTPException(409, "Policy is not active")
    eff, end = date.fromisoformat(policy["effective_date"]), date.fromisoformat(policy["end_date"])
    if not (eff <= body.service_date <= end) or body.service_date > now().date():
        raise HTTPException(422, "Service date must be within the policy period and not in the future")
    c = Claim(
        policy_id=policy["id"], policy_number=policy["policy_number"], owner_id=user.id, region=policy["region"],
        service_date=body.service_date, provider_name=body.provider_name, description=body.description,
        amount_claimed=body.amount_claimed, status="SUBMITTED",
        history=[{"from": None, "to": "SUBMITTED", "actor": f"client:{user.id}", "note": None, "at": now().isoformat()}],
    )
    db.add(c)
    db.flush()
    c.claim_number = f"DEMO-CLM-{c.id:06d}"
    db.commit()
    return _out(c)


@router.get("", response_model=list[ClaimOut])
def list_claims(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Claim).order_by(Claim.id.desc())
    if user.role == "client":
        q = q.where(Claim.owner_id == user.id)
    elif user.role == "agent":
        q = q.where(Claim.region == user.region)
    return [_out(c) for c in db.scalars(q)]


@router.get("/{claim_id}", response_model=ClaimOut)
def get_claim(claim_id: int, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(Claim, claim_id)
    if not c or not _visible(user, c):
        raise HTTPException(404, "Claim not found")
    return _out(c)


@router.post("/{claim_id}/status", response_model=ClaimOut)
def update_status(claim_id: int, body: StatusIn, user: CurrentUser = Depends(require_roles(*STAFF_ROLES)), db: Session = Depends(get_db)):
    c = db.get(Claim, claim_id)
    if not c or not _visible(user, c):
        raise HTTPException(404, "Claim not found")
    if body.status == c.status:
        return _out(c)
    if body.status not in TRANSITIONS[c.status]:
        raise HTTPException(409, f"Invalid transition {c.status} -> {body.status}")
    c.history = list(c.history or []) + [{
        "from": c.status, "to": body.status, "actor": f"{user.role}:{user.name or user.id}",
        "note": f"[DEMO] {body.note}", "at": now().isoformat(),
    }]
    c.status = body.status
    c.updated_at = now()
    db.commit()
    return _out(c)


def create_app(database_url: str | None = None):
    return build_app("claims", Base, [router], database_url)


app = create_app()
