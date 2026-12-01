"""Underwriting service — records EXPLICIT staff test actions only.

There is deliberately no automated underwriting, scoring or medical decision
logic here. Every decision is a human (staff) demo action with a note.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, Integer, String, Text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from insurance_common.app_factory import build_app
from insurance_common.auth import STAFF_ROLES, CurrentUser, require_roles
from insurance_common.clients import UpstreamError, call_service, get_json_or_404
from insurance_common.db import get_db


class Base(DeclarativeBase):
    pass


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(Integer, index=True)
    reviewer_id: Mapped[int] = mapped_column(Integer)
    reviewer_name: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(30))  # START_REVIEW | REQUEST_INFO | DECISION_APPROVED | DECISION_DECLINED
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class NoteIn(BaseModel):
    note: str = Field(min_length=1, max_length=2000)


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(APPROVED|DECLINED)$")
    note: str = Field(min_length=1, max_length=2000)
    demo_acknowledged: bool = Field(description="Reviewer confirms this is a test/demo decision, not real underwriting")


class ReviewOut(BaseModel):
    id: int
    application_id: int
    reviewer_id: int
    reviewer_name: str
    action: str
    note: str | None
    created_at: datetime


staff = require_roles(*STAFF_ROLES)
router = APIRouter(prefix="/api/v1/reviews", tags=["reviews"])


def _authorize(app_id: int, user: CurrentUser) -> dict:
    app = get_json_or_404("application", f"/internal/applications/{app_id}", "Application not found")
    if not user.can_see_region(app["region"]):
        raise HTTPException(404, "Application not found")
    return app


def _set_status(app_id: int, status: str, user: CurrentUser, note: str | None) -> dict:
    resp = call_service(
        "application", "POST", f"/internal/applications/{app_id}/status",
        json={"status": status, "actor": f"{user.role}:{user.name or user.id}", "note": note},
    )
    if resp.status_code == 409:
        raise HTTPException(409, resp.json().get("detail", "Invalid status transition"))
    if resp.status_code >= 400:
        raise UpstreamError(502, f"application service error ({resp.status_code})")
    return resp.json()


def _log(db: Session, app_id: int, user: CurrentUser, action: str, note: str | None) -> None:
    db.add(Review(application_id=app_id, reviewer_id=user.id, reviewer_name=user.name or str(user.id), action=action, note=note))
    db.commit()


@router.get("/{app_id}", response_model=list[ReviewOut])
def list_reviews(app_id: int, user: CurrentUser = Depends(staff), db: Session = Depends(get_db)):
    _authorize(app_id, user)
    rows = db.scalars(select(Review).where(Review.application_id == app_id).order_by(Review.id))
    return [ReviewOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/{app_id}/start")
def start_review(app_id: int, user: CurrentUser = Depends(staff), db: Session = Depends(get_db)):
    _authorize(app_id, user)
    app = _set_status(app_id, "UNDER_REVIEW", user, "Review started")
    _log(db, app_id, user, "START_REVIEW", None)
    return app


@router.post("/{app_id}/request-info")
def request_info(app_id: int, body: NoteIn, user: CurrentUser = Depends(staff), db: Session = Depends(get_db)):
    _authorize(app_id, user)
    app = _set_status(app_id, "INFO_REQUESTED", user, body.note)
    _log(db, app_id, user, "REQUEST_INFO", body.note)
    return app


@router.post("/{app_id}/decision")
def record_decision(app_id: int, body: DecisionIn, user: CurrentUser = Depends(staff), db: Session = Depends(get_db)):
    if not body.demo_acknowledged:
        raise HTTPException(422, "Confirm this is a demo/test decision before recording it")
    current = _authorize(app_id, user)
    if current["status"] != "UNDER_REVIEW":
        raise HTTPException(409, f"Decisions can only be recorded while UNDER_REVIEW (currently {current['status']})")
    app = _set_status(app_id, body.decision, user, f"[DEMO DECISION] {body.note}")
    _log(db, app_id, user, f"DECISION_{body.decision}", body.note)
    return app


def create_app(database_url: str | None = None):
    return build_app("underwriting", Base, [router], database_url)


app = create_app()
