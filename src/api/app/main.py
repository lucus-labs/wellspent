import logging

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import config_value, public_base_path
from app.features import FEATURE_ROUTERS
from app.modules.auth.access import enforce_sign_in
from app.modules.auth.auth import create_auth_router
from app.modules.auth.security import build_settings


def configure_logging() -> None:
    """Emit application audit events, which Uvicorn's own configuration drops."""
    application_logger = logging.getLogger("wellspent")
    application_logger.setLevel(logging.INFO)
    if not application_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        application_logger.addHandler(handler)


def database_is_ready() -> bool:
    database_url = config_value("DATABASE_URL")
    if not database_url:
        return False

    try:
        with (
            psycopg.connect(database_url, connect_timeout=2) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True
    except psycopg.Error:
        return False


class BasePathMiddleware:
    def __init__(self, app: ASGIApp, base_path: str) -> None:
        self.app = app
        self.base_path = base_path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in {"http", "websocket"}:
            scope["root_path"] = self.base_path
        await self.app(scope, receive, send)


def create_app(base_url: str) -> FastAPI:
    base_path = public_base_path(base_url)
    settings = build_settings(config_value, base_url, base_path)
    app = FastAPI(
        title="wellspent API", docs_url=None, redoc_url=None, openapi_url=None
    )
    enforce_sign_in(app, settings)

    @app.get("/health")
    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    @app.get("/api/ready")
    def ready() -> JSONResponse:
        if database_is_ready():
            return JSONResponse(
                status_code=200,
                content={"status": "ready", "database": "ok"},
            )

        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unavailable"},
        )

    app.include_router(create_auth_router(settings))
    for router in FEATURE_ROUTERS:
        app.include_router(router)
    app.add_middleware(BasePathMiddleware, base_path=base_path)
    return app


configure_logging()
app = create_app(
    config_value("PUBLIC_BASE_URL", "http://localhost:8000") or "http://localhost:8000"
)
