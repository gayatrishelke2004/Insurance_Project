import os
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import DeclarativeBase, Session

from .config import check_secrets
from .db import make_session_factory

DEMO_NOTICE = (
    "DEMO ONLY: synthetic data, illustrative prices, mock payments. "
    "Not production-ready and not compliant with insurance, health-data or payment regulations."
)


def build_app(
    name: str,
    base: type[DeclarativeBase],
    routers: list[APIRouter],
    database_url: str | None = None,
    seed: Callable[[Session], None] | None = None,
) -> FastAPI:
    url = database_url or os.getenv("DATABASE_URL") or f"sqlite:///./{name}.db"

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        check_secrets()
        engine = app.state.session_factory.kw["bind"]
        base.metadata.create_all(engine)
        if seed:
            with app.state.session_factory() as db:
                seed(db)
        yield

    app = FastAPI(title=f"{name} service (demo)", description=DEMO_NOTICE, lifespan=lifespan)
    app.state.session_factory = make_session_factory(url)
    app.state.service_name = name

    health = APIRouter(prefix="/health", tags=["health"])

    @health.get("/live")
    def live():
        return {"status": "ok", "service": name}

    @health.get("/ready")
    def ready(request: Request):
        try:
            with request.app.state.session_factory() as db:
                db.execute(text("SELECT 1"))
        except Exception:
            return JSONResponse({"status": "unavailable", "service": name, "database": "down"}, status_code=503)
        return {"status": "ready", "service": name, "database": "up"}

    app.include_router(health)
    for r in routers:
        app.include_router(r)
    return app
