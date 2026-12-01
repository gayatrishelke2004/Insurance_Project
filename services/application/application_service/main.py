from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from insurance_common.app_factory import build_app
from insurance_common.auth import CurrentUser, current_user, require_roles, require_service_token
from insurance_common.clients import get_json_or_404
from insurance_common.db import get_db

# Allowed transitions. Same-status updates are treated as idempotent no-ops.
TRANSITIONS: dict[str, set[str]] = {
    "SUBMITTED": {"UNDER_REVIEW"},
    "UNDER_REVIEW": {"INFO_REQUESTED", "APPROVED", "DECLINED"},
    "INFO_REQUESTED": {"UNDER_REVIEW"},
    "APPROVED": {"ISSUED"},
    "DECLINED": set(),
    "ISSUED": set(),
}
STATUSES = tuple(TRANSITIONS)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    quote_id: Mapped[str] = mapped_column(String(36), unique=True)  # one application per quote
    plan_id: Mapped[int] = mapped_column(Integer)
    plan_name: Mapped[str] = mapped_column(String(120))
    coverage: Mapped[str] = mapped_column(String(40))
    monthly_premium: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    region: Mapped[str] = mapped_column(String(20), index=True)
    applicant_full_name: Mapped[str] = mapped_column(String(120))
    applicant_date_of_birth: Mapped[date] = mapped_column(Date)
    contact_email: Mapped[str] = mapped_column(String(255))
    synthetic_data_confirmed: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(20), default="SUBMITTED")
    history: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    messages: Mapped[list["Message"]] = relationship(order_by="Message.id", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "application_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # INFO_REQUEST | CLIENT_RESPONSE
    author: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ApplicationIn(BaseModel):
    quote_id: str
    applicant_full_name: str = Field(min_length=2, max_length=120)
    applicant_date_of_birth: date
    contact_email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
    synthetic_data_confirmed: bool = Field(description="Applicant confirms all details are synthetic demo data")


class RespondIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class StatusIn(BaseModel):
    status: str = Field(pattern="^(" + "|".join(STATUSES) + ")$")
    actor: str = Field(max_length=120)
    note: str | None = Field(default=None, max_length=2000)


class MessageOut(BaseModel):
    id: int
    kind: str
    author: str
    body: str
    created_at: datetime


class ApplicationOut(BaseModel):
    id: int
    owner_id: int
    quote_id: str
    plan_id: int
    plan_name: str
    coverage: str
    monthly_premium: Decimal
    region: str
    applicant_full_name: str
    applicant_date_of_birth: date
    contact_email: str
    status: str
    history: list
    messages: list[MessageOut]
    created_at: datetime
    updated_at: datetime


def _out(a: Application) -> ApplicationOut:
    return ApplicationOut(
        id=a.id, owner_id=a.owner_id, quote_id=a.quote_id, plan_id=a.plan_id, plan_name=a.plan_name,
        coverage=a.coverage, monthly_premium=a.monthly_premium, region=a.region,
        applicant_full_name=a.applicant_full_name, applicant_date_of_birth=a.applicant_date_of_birth,
        contact_email=a.contact_email, status=a.status, history=list(a.history or []),
        messages=[MessageOut(id=m.id, kind=m.kind, author=m.author, body=m.body, created_at=m.created_at) for m in a.messages],
        created_at=a.created_at, updated_at=a.updated_at,
    )


def _record(a: Application, status: str, actor: str, note: str | None) -> None:
    a.history = list(a.history or []) + [
        {"from": a.status, "to": status, "actor": actor, "note": note, "at": now().isoformat()}
    ]
    a.status = status
    a.updated_at = now()


def visible_to(user: CurrentUser, a: Application) -> bool:
    if user.role == "client":
        return a.owner_id == user.id
    return user.can_see_region(a.region)


def _load_visible(app_id: int, user: CurrentUser, db: Session) -> Application:
    a = db.get(Application, app_id)
    if not a or not visible_to(user, a):
        raise HTTPException(404, "Application not found")  # 404 avoids leaking existence
    return a


router = APIRouter(prefix="/api/v1/applications", tags=["applications"])


@router.post("", response_model=ApplicationOut, status_code=201)
def submit(body: ApplicationIn, user: CurrentUser = Depends(require_roles("client")), db: Session = Depends(get_db)):
    if not body.synthetic_data_confirmed:
        raise HTTPException(422, "Please confirm that all details are synthetic demo data")
    quote = get_json_or_404("quote", f"/internal/quotes/{body.quote_id}", "Quote not found")
    if quote["owner_id"] not in (None, user.id):
        raise HTTPException(404, "Quote not found")
    if quote["expired"]:
        raise HTTPException(422, "Quote has expired — please request a new illustrative quote")
    a = Application(
        owner_id=user.id, quote_id=quote["id"], plan_id=quote["plan_id"], plan_name=quote["plan_name"],
        coverage=quote["coverage"], monthly_premium=Decimal(str(quote["monthly_premium"])), region=quote["region"],
        applicant_full_name=body.applicant_full_name, applicant_date_of_birth=body.applicant_date_of_birth,
        contact_email=body.contact_email, synthetic_data_confirmed=True, status="SUBMITTED",
        history=[{"from": None, "to": "SUBMITTED", "actor": f"client:{user.id}", "note": None, "at": now().isoformat()}],
    )
    db.add(a)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An application already exists for this quote")
    return _out(a)


@router.get("", response_model=list[ApplicationOut])
def list_applications(status: str | None = None, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Application).order_by(Application.id.desc())
    if user.role == "client":
        q = q.where(Application.owner_id == user.id)
    elif user.role == "agent":
        q = q.where(Application.region == user.region)
    if status:
        q = q.where(Application.status == status)
    return [_out(a) for a in db.scalars(q)]


@router.get("/{app_id}", response_model=ApplicationOut)
def get_application(app_id: int, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return _out(_load_visible(app_id, user, db))


@router.post("/{app_id}/respond", response_model=ApplicationOut)
def respond(app_id: int, body: RespondIn, user: CurrentUser = Depends(require_roles("client")), db: Session = Depends(get_db)):
    a = _load_visible(app_id, user, db)
    if a.status != "INFO_REQUESTED":
        raise HTTPException(409, "No information request is open for this application")
    a.messages.append(Message(kind="CLIENT_RESPONSE", author=user.name or f"client:{user.id}", body=body.message))
    _record(a, "UNDER_REVIEW", f"client:{user.id}", "Client responded to information request")
    db.commit()
    return _out(a)


internal = APIRouter(prefix="/internal/applications", tags=["internal"], dependencies=[Depends(require_service_token)])


@internal.get("/{app_id}", response_model=ApplicationOut)
def internal_get(app_id: int, db: Session = Depends(get_db)):
    a = db.get(Application, app_id)
    if not a:
        raise HTTPException(404, "Application not found")
    return _out(a)


@internal.post("/{app_id}/status", response_model=ApplicationOut)
def internal_set_status(app_id: int, body: StatusIn, db: Session = Depends(get_db)):
    a = db.scalar(select(Application).where(Application.id == app_id).with_for_update())
    if not a:
        raise HTTPException(404, "Application not found")
    if a.status == body.status:
        return _out(a)  # idempotent
    if body.status not in TRANSITIONS[a.status]:
        raise HTTPException(409, f"Invalid transition {a.status} -> {body.status}")
    if body.status == "INFO_REQUESTED":
        if not body.note:
            raise HTTPException(422, "An information request needs a message")
        a.messages.append(Message(kind="INFO_REQUEST", author=body.actor, body=body.note))
    _record(a, body.status, body.actor, body.note)
    db.commit()
    return _out(a)


def create_app(database_url: str | None = None):
    return build_app("application", Base, [router, internal], database_url)


app = create_app()
