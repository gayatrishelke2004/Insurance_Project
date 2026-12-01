import pytest

from insurance_common.config import check_secrets


def test_refuses_placeholder_secrets(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "change-me-jwt-secret")
    monkeypatch.setenv("ALLOW_INSECURE_DEMO_SECRETS", "false")
    with pytest.raises(RuntimeError):
        check_secrets()
    monkeypatch.setenv("ALLOW_INSECURE_DEMO_SECRETS", "true")
    check_secrets()  # explicit local-demo opt-in
