from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, Integer, String, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from insurance_common.app_factory import build_app
from insurance_common.auth import CurrentUser, create_access_token, current_user, hash_password, verify_password
from insurance_common.db import get_db

REGIONS = ("NORTH", "SOUTH", "EAST", "WEST")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    region: Mapped[str | None] = mapped_column(String(20), nullable=True)
    display_name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


DEMO_USERS = [
    # email, password, role, region, name — synthetic demo accounts only
    ("client@demo.test", "DemoClient123!", "client", "NORTH", "Casey Client (synthetic)"),
    ("client2@demo.test", "DemoClient123!", "client", "SOUTH", "Sam Second (synthetic)"),
    ("agent.north@demo.test", "DemoAgent123!", "agent", "NORTH", "Alex Agent – North"),
    ("agent.south@demo.test", "DemoAgent123!", "agent", "SOUTH", "Jordan Agent – South"),
    ("admin@demo.test", "DemoAdmin123!", "admin", None, "Ada Admin"),
]


def seed(db: Session) -> None:
    for email, pw, role, region, name in DEMO_USERS:
        if not db.scalar(select(User).where(User.email == email)):
            db.add(User(email=email, password_hash=hash_password(pw), role=role, region=region, display_name=name))
    db.commit()


EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterIn(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=255)
    password: str = Field(min_length=10, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)
    region: str = Field(pattern="^(NORTH|SOUTH|EAST|WEST)$")


class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    role: str
    region: str | None
    display_name: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


def _user_out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, role=u.role, region=u.region, display_name=u.display_name)


def _token_for(u: User) -> TokenOut:
    token = create_access_token(u.id, u.email, u.role, u.region, u.display_name)
    return TokenOut(access_token=token, user=_user_out(u))


router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    # Self-registration always creates a client; staff accounts are seeded only.
    u = User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        role="client",
        region=body.region,
        display_name=body.display_name,
    )
    db.add(u)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered")
    return _token_for(u)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.lower()))
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Invalid email or password")
    return _token_for(u)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(User, user.id)
    if not u:
        raise HTTPException(404, "User not found")
    return _user_out(u)


def create_app(database_url: str | None = None):
    return build_app("identity", Base, [router], database_url, seed)


app = create_app()
