import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings

ROLES = ("client", "agent", "admin")
STAFF_ROLES = ("agent", "admin")

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: int
    email: str
    role: str
    region: str | None
    name: str

    @property
    def is_staff(self) -> bool:
        return self.role in STAFF_ROLES

    def can_see_region(self, region: str | None) -> bool:
        if self.role == "admin":
            return True
        if self.role == "agent":
            return region is not None and region == self.region
        return False


# --- passwords -------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return hmac.compare_digest(candidate, digest)


# --- tokens ----------------------------------------------------------------

def create_access_token(user_id: int, email: str, role: str, region: str | None, name: str) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "region": region,
        "name": name,
        "iat": now,
        "exp": now + timedelta(minutes=s.jwt_ttl_minutes),
        "iss": "demo-identity",
    }
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> CurrentUser:
    s = get_settings()
    try:
        data = jwt.decode(token, s.jwt_secret, algorithms=["HS256"], issuer="demo-identity")
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    if data.get("role") not in ROLES:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token role")
    return CurrentUser(
        id=int(data["sub"]),
        email=data["email"],
        role=data["role"],
        region=data.get("region"),
        name=data.get("name", ""),
    )


def optional_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> CurrentUser | None:
    if creds is None:
        return None
    return decode_token(creds.credentials)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> CurrentUser:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return decode_token(creds.credentials)


def require_roles(*roles: str):
    def dep(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")
        return user

    return dep


def require_service_token(x_service_token: str | None = Header(default=None)) -> None:
    expected = get_settings().internal_service_token
    if not x_service_token or not hmac.compare_digest(x_service_token, expected):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Internal endpoint")
