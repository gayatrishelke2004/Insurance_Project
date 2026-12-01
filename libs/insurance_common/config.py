import os
from dataclasses import dataclass

PLACEHOLDER_PREFIX = "change-me"


@dataclass(frozen=True)
class Settings:
    jwt_secret: str
    internal_service_token: str
    sandbox_webhook_secret: str
    allow_insecure_demo_secrets: bool
    jwt_ttl_minutes: int


def get_settings() -> Settings:
    """Read settings from the environment each time (keeps tests simple)."""
    s = Settings(
        jwt_secret=os.getenv("JWT_SECRET", "change-me-jwt-secret"),
        internal_service_token=os.getenv("INTERNAL_SERVICE_TOKEN", "change-me-internal-token"),
        sandbox_webhook_secret=os.getenv("SANDBOX_WEBHOOK_SECRET", "change-me-webhook-secret"),
        allow_insecure_demo_secrets=os.getenv("ALLOW_INSECURE_DEMO_SECRETS", "false").lower() == "true",
        jwt_ttl_minutes=int(os.getenv("JWT_TTL_MINUTES", "480")),
    )
    return s


def check_secrets() -> None:
    s = get_settings()
    weak = [
        name
        for name, value in (
            ("JWT_SECRET", s.jwt_secret),
            ("INTERNAL_SERVICE_TOKEN", s.internal_service_token),
            ("SANDBOX_WEBHOOK_SECRET", s.sandbox_webhook_secret),
        )
        if value.startswith(PLACEHOLDER_PREFIX) or len(value) < 16
    ]
    if weak and not s.allow_insecure_demo_secrets:
        raise RuntimeError(
            f"Refusing to start: placeholder/weak secrets for {', '.join(weak)}. "
            "Set real values in .env or ALLOW_INSECURE_DEMO_SECRETS=true for a local demo."
        )


def service_url(service: str) -> str:
    defaults = {
        "identity": "http://localhost:8001",
        "catalog": "http://localhost:8002",
        "quote": "http://localhost:8003",
        "application": "http://localhost:8004",
        "underwriting": "http://localhost:8005",
        "payment": "http://localhost:8006",
        "policy": "http://localhost:8007",
        "claims": "http://localhost:8008",
    }
    return os.getenv(f"{service.upper()}_SERVICE_URL", defaults[service])
