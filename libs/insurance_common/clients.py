"""Service-to-service HTTP client.

Services only talk to each other through APIs. Tests register in-process
clients (Starlette TestClient instances) via ``register_client``.
"""

import httpx
from fastapi import HTTPException

from .config import get_settings, service_url

_overrides: dict[str, httpx.Client] = {}


def register_client(service: str, client: httpx.Client) -> None:
    _overrides[service] = client


def clear_clients() -> None:
    _overrides.clear()


class UpstreamError(HTTPException):
    pass


def call_service(service: str, method: str, path: str, *, json: dict | None = None, timeout: float = 10.0) -> httpx.Response:
    headers = {"X-Service-Token": get_settings().internal_service_token}
    try:
        if service in _overrides:
            return _overrides[service].request(method, path, json=json, headers=headers)
        with httpx.Client(base_url=service_url(service), timeout=timeout) as client:
            return client.request(method, path, json=json, headers=headers)
    except httpx.HTTPError as exc:
        raise UpstreamError(503, f"{service} service unavailable: {exc.__class__.__name__}")


def get_json_or_404(service: str, path: str, not_found_detail: str) -> dict:
    resp = call_service(service, "GET", path)
    if resp.status_code == 404:
        raise HTTPException(404, not_found_detail)
    if resp.status_code >= 400:
        raise UpstreamError(502, f"{service} service error ({resp.status_code})")
    return resp.json()
