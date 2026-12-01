"""Runs all eight services in-process (each with its own SQLite database file)
and routes service-to-service HTTP calls to in-process test clients."""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ["identity", "catalog", "quote", "application", "underwriting", "payment", "policy", "claims"]

sys.path.insert(0, str(ROOT / "libs"))
for s in SERVICES:
    sys.path.insert(0, str(ROOT / "services" / s))

os.environ.update(
    JWT_SECRET="test-jwt-secret-0123456789abcdef",
    INTERNAL_SERVICE_TOKEN="test-internal-token-0123456789",
    SANDBOX_WEBHOOK_SECRET="test-webhook-secret-0123456789",
    ALLOW_INSECURE_DEMO_SECRETS="false",
)

from fastapi.testclient import TestClient  # noqa: E402

from insurance_common import clients  # noqa: E402


class System:
    def __init__(self, tmp_path: Path):
        import importlib

        self.apps = {}
        self.clients: dict[str, TestClient] = {}
        for s in SERVICES:
            module = importlib.import_module(f"{s}_service.main")
            app = module.create_app(f"sqlite:///{tmp_path / s}.db")
            self.apps[s] = app
            client = TestClient(app, raise_server_exceptions=True)
            client.__enter__()  # runs lifespan (create tables, seed)
            self.clients[s] = client
            clients.register_client(s, client)

    def close(self):
        for c in self.clients.values():
            c.__exit__(None, None, None)
        clients.clear_clients()

    def __getattr__(self, name):  # sys.identity, sys.payment, ...
        if name in SERVICES:
            return self.clients[name]
        raise AttributeError(name)

    def login(self, email: str, password: str) -> dict:
        r = self.clients["identity"].post("/api/v1/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def system(tmp_path):
    s = System(tmp_path)
    yield s
    s.close()


@pytest.fixture
def client_h(system):
    return system.login("client@demo.test", "DemoClient123!")


@pytest.fixture
def client2_h(system):
    return system.login("client2@demo.test", "DemoClient123!")


@pytest.fixture
def agent_north_h(system):
    return system.login("agent.north@demo.test", "DemoAgent123!")


@pytest.fixture
def agent_south_h(system):
    return system.login("agent.south@demo.test", "DemoAgent123!")


@pytest.fixture
def admin_h(system):
    return system.login("admin@demo.test", "DemoAdmin123!")
