"""Payment service — MOCK SANDBOX ONLY.

No real money moves. No card numbers or bank details are accepted or stored.
A built-in mock provider delivers HMAC-signed webhooks back to this service.
"""

import hashlib
import hmac
import json
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, Index, Integer, Numeric, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from insurance_common.app_factory import build_app
from insurance_common.auth import CurrentUser, current_user, require_roles, require_service_token
from insurance_common.clients import UpstreamError, call_service, get_json_or_404
from insurance_common.config import get_settings
from insurance_common.db import get_db

log = logging.getLogger("payment")

SANDBOX_NOTICE = "SANDBOX / MOCK PAYMENT — no real charge is made and no card details are collected."
CURRENCY = "DEMO-USD"
OPEN_STATUSES = ("PENDING", "SUCCEEDED")


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    application_id: Mapped[int] = mapped_column(Integer, index=True)
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    region: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(12), default=CURRENCY)
    status: Mapped[str] = mapped_column(String(20), default="PENDING")  # PENDING | SUCCEEDED | FAILED
    idempotency_key: Mapped[str] = mapped_column(String(100))
    sandbox_reference: Mapped[str] = mapped_column(String(64), unique=True, default=lambda: f"sbx_{uuid.uuid4().hex}")
    failure_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    policy_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    __table_args__ = (
        UniqueConstraint("owner_id", "idempotency_key", name="uq_payment_idempotency"),
        # At most one PENDING-or-SUCCEEDED payment per application, enforced by the database.
        Index(
            "uq_payment_open_per_application", "application_id", unique=True,
            postgresql_where=status.in_(OPEN_STATUSES), sqlite_where=status.in_(OPEN_STATUSES),
        ),
    )


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True)
    sandbox_reference: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(20))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PaymentIn(BaseModel):
    application_id: int


class SimulateIn(BaseModel):
    outcome: str = Field(pattern="^(success|failure)$")


class PaymentOut(BaseModel):
    id: str
    application_id: int
    owner_id: int
    amount: Decimal
    currency: str
    status: str
    sandbox_reference: str
    failure_reason: str | None
    policy_id: int | None
    created_at: datetime
    updated_at: datetime
    sandbox: bool = True
    notice: str = SANDBOX_NOTICE


def _out(p: Payment) -> PaymentOut:
    return PaymentOut.model_validate(p, from_attributes=True)


# --- mock provider signing -------------------------------------------------

def sign(raw: bytes) -> str:
    return hmac.new(get_settings().sandbox_webhook_secret.encode(), raw, hashlib.sha256).hexdigest()


def build_webhook(sandbox_reference: str, outcome: str, event_id: str | None = None) -> tuple[bytes, str]:
    payload = {
        "event_id": event_id or f"evt_{uuid.uuid4().hex}",
        "type": "payment.succeeded" if outcome == "success" else "payment.failed",
        "sandbox_reference": sandbox_reference,
        "outcome": outcome,
        "sandbox": True,
    }
    raw = json.dumps(payload, sort_keys=True).encode()
    return raw, sign(raw)


# --- core logic --------------------------------------------------------------

def _trigger_issuance(db: Session, p: Payment) -> str:
    """Ask Policy to issue. Idempotent on the Policy side; safe to repeat."""
    if p.status != "SUCCEEDED":
        return "not_applicable"
    if p.policy_id is not None:
        return "issued"
    try:
        resp = call_service("policy", "POST", "/internal/policies/issue",
                            json={"application_id": p.application_id, "payment_id": p.id})
    except UpstreamError:
        log.warning("Policy service unavailable; issuance for payment %s deferred", p.id)
        return "pending_retry"
    if resp.status_code in (200, 201):
        p.policy_id = resp.json()["id"]
        p.updated_at = now()
        db.commit()
        return "issued"
    log.warning("Policy issuance refused for payment %s: %s %s", p.id, resp.status_code, resp.text)
    return "pending_retry"


def process_webhook(db: Session, raw: bytes, signature: str | None) -> dict:
    if not signature or not hmac.compare_digest(sign(raw), signature):
        raise HTTPException(401, "Invalid sandbox signature")
    try:
        evt = json.loads(raw)
        event_id, ref, outcome = evt["event_id"], evt["sandbox_reference"], evt["outcome"]
    except (ValueError, KeyError):
        raise HTTPException(400, "Malformed sandbox event")
    if outcome not in ("success", "failure"):
        raise HTTPException(400, "Unknown outcome")

    db.add(WebhookEvent(event_id=event_id, sandbox_reference=ref, outcome=outcome))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        p = db.scalar(select(Payment).where(Payment.sandbox_reference == ref))
        # Duplicate delivery: no state change, but nudge issuance if it is still outstanding.
        issuance = _trigger_issuance(db, p) if p else "not_applicable"
        return {"result": "duplicate_ignored", "event_id": event_id, "issuance": issuance}

    p = db.scalar(select(Payment).where(Payment.sandbox_reference == ref).with_for_update())
    if not p:
        db.rollback()
        raise HTTPException(404, "Unknown sandbox reference")
    if p.status == "PENDING":
        if outcome == "success":
            p.status = "SUCCEEDED"
        else:
            p.status = "FAILED"
            p.failure_reason = "Sandbox simulated decline (test only)"
        p.updated_at = now()
        result = "applied"
    else:
        result = "ignored_terminal_state"  # terminal payments never change
    db.commit()
    return {"result": result, "event_id": event_id, "payment_status": p.status, "issuance": _trigger_issuance(db, p)}


# --- routes ------------------------------------------------------------------

router = APIRouter(prefix="/api/v1/payments", tags=["payments (sandbox)"])
client_only = require_roles("client")


def _owned(db: Session, payment_id: str, user: CurrentUser) -> Payment:
    p = db.get(Payment, payment_id)
    if not p or p.owner_id != user.id:
        raise HTTPException(404, "Payment not found")
    return p


@router.post("", response_model=PaymentOut, status_code=201)
def create_payment(
    body: PaymentIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: CurrentUser = Depends(client_only),
    db: Session = Depends(get_db),
):
    if not idempotency_key or not (8 <= len(idempotency_key) <= 100):
        raise HTTPException(400, "Idempotency-Key header (8-100 chars) is required")

    existing = db.scalar(select(Payment).where(Payment.owner_id == user.id, Payment.idempotency_key == idempotency_key))
    if existing:
        if existing.application_id != body.application_id:
            raise HTTPException(422, "Idempotency-Key was already used for a different request")
        return _out(existing)

    app = get_json_or_404("application", f"/internal/applications/{body.application_id}", "Application not found")
    if app["owner_id"] != user.id:
        raise HTTPException(404, "Application not found")
    if app["status"] == "ISSUED":
        raise HTTPException(409, "A policy has already been issued for this application")
    if app["status"] != "APPROVED":
        raise HTTPException(409, "Payment is only available after the application is approved (demo decision)")

    open_payment = db.scalar(
        select(Payment).where(Payment.application_id == body.application_id, Payment.status.in_(OPEN_STATUSES))
    )
    if open_payment:
        if open_payment.status == "SUCCEEDED":
            raise HTTPException(409, "This application has already been paid (sandbox)")
        return _out(open_payment)  # reuse the open checkout rather than creating a duplicate

    p = Payment(
        application_id=body.application_id, owner_id=user.id, region=app["region"],
        amount=Decimal(str(app["monthly_premium"])), idempotency_key=idempotency_key,
    )
    db.add(p)
    try:
        db.commit()
    except IntegrityError:  # concurrent request won the race
        db.rollback()
        winner = db.scalar(select(Payment).where(
            (Payment.owner_id == user.id) & (Payment.idempotency_key == idempotency_key)
            | (Payment.application_id == body.application_id) & Payment.status.in_(OPEN_STATUSES)
        ))
        if not winner:
            raise HTTPException(409, "Conflicting payment request")
        return _out(winner)
    return _out(p)


@router.get("", response_model=list[PaymentOut])
def list_payments(application_id: int | None = None, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Payment).order_by(Payment.created_at.desc())
    if user.role == "client":
        q = q.where(Payment.owner_id == user.id)
    elif user.role == "agent":
        q = q.where(Payment.region == user.region)
    if application_id is not None:
        q = q.where(Payment.application_id == application_id)
    return [_out(p) for p in db.scalars(q)]


@router.get("/{payment_id}", response_model=PaymentOut)
def get_payment(payment_id: str, user: CurrentUser = Depends(client_only), db: Session = Depends(get_db)):
    return _out(_owned(db, payment_id, user))


@router.post("/{payment_id}/sandbox/simulate")
def simulate(payment_id: str, body: SimulateIn, user: CurrentUser = Depends(client_only), db: Session = Depends(get_db)):
    """The mock provider 'completes' checkout and delivers a signed webhook."""
    p = _owned(db, payment_id, user)
    if p.status != "PENDING":
        return {"result": "already_final", "payment": _out(p)}
    raw, sig = build_webhook(p.sandbox_reference, body.outcome)
    result = process_webhook(db, raw, sig)
    db.refresh(p)
    return {**result, "payment": _out(p)}


@router.post("/{payment_id}/retry-issuance")
def retry_issuance(payment_id: str, user: CurrentUser = Depends(client_only), db: Session = Depends(get_db)):
    p = _owned(db, payment_id, user)
    return {"issuance": _trigger_issuance(db, p), "payment": _out(p)}


async def _raw_body(request: Request) -> bytes:
    return await request.body()


@router.post("/webhook")
def webhook(raw: bytes = Depends(_raw_body), x_sandbox_signature: str | None = Header(default=None), db: Session = Depends(get_db)):
    # Sync handler (threadpool) on purpose: issuance makes blocking calls that call back into this service.
    return process_webhook(db, raw, x_sandbox_signature)


internal = APIRouter(prefix="/internal/payments", tags=["internal"], dependencies=[Depends(require_service_token)])


@internal.get("/{payment_id}", response_model=PaymentOut)
def internal_get(payment_id: str, db: Session = Depends(get_db)):
    p = db.get(Payment, payment_id)
    if not p:
        raise HTTPException(404, "Payment not found")
    return _out(p)


def create_app(database_url: str | None = None):
    return build_app("payment", Base, [router, internal], database_url)


app = create_app()
