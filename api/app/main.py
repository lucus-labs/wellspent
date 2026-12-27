import logging
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.routing import Match
from starlette.types import ASGIApp, Receive, Scope, Send

from app.auth import create_auth_router
from app.security import build_settings, check_session_csrf, current_session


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


def config_value(name: str, default: str | None = None) -> str | None:
    file_name = os.getenv(f"{name}_FILE")
    if file_name:
        try:
            return Path(file_name).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise RuntimeError(f"{name}_FILE could not be read: {file_name}") from exc

    value = os.getenv(name)
    return value if value is not None else default


def public_base_path(url: str) -> str:
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("PUBLIC_BASE_URL must be an absolute HTTP(S) URL") from exc

    path = parsed.path.rstrip("/")
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or (port is not None and port == 0)
        or not re.fullmatch(r"[A-Za-z0-9._~/-]*", path)
        or any(part in {"", ".", ".."} for part in path.split("/")[1:])
    ):
        raise ValueError(
            "PUBLIC_BASE_URL must be an HTTP(S) origin with an optional plain path"
        )
    return path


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
    public_routes = {
        ("GET", "/health"),
        ("GET", "/ready"),
        ("GET", "/api/health"),
        ("GET", "/api/ready"),
        ("GET", "/api/auth/config"),
        ("GET", "/api/auth/csrf"),
        ("POST", "/api/auth/login"),
        ("POST", "/api/auth/oidc/start"),
        ("POST", "/api/auth/oidc/access/start"),
        ("GET", "/api/auth/oidc/callback"),
    }
    password_change_routes = {
        ("GET", "/api/auth/session"),
        ("POST", "/api/auth/password"),
        ("POST", "/api/auth/logout"),
    }
    health_routes = {
        ("GET", "/health"),
        ("GET", "/ready"),
        ("GET", "/api/health"),
        ("GET", "/api/ready"),
    }

    @app.middleware("http")
    async def enforce_route_security(request: Request, call_next):
        path = request.scope["path"]
        if base_path and (path == base_path or path.startswith(f"{base_path}/")):
            path = path[len(base_path) :] or "/"
        route_key = (request.method, path)
        route_exists = any(
            route.matches(request.scope)[0] == Match.FULL for route in app.router.routes
        )
        if (
            route_exists
            and settings.mode != "disabled"
            and route_key not in health_routes
            and request.url.scheme != "https"
        ):
            return JSONResponse(status_code=400, content={"detail": "HTTPS required"})
        if route_exists and route_key not in public_routes:
            if settings.mode == "disabled":
                return JSONResponse(
                    status_code=503,
                    content={"detail": "Authentication is not configured"},
                )
            try:
                session = await run_in_threadpool(current_session, request, settings)
                if request.method not in {"GET", "HEAD", "OPTIONS"}:
                    check_session_csrf(request, settings, session)
            except HTTPException as exc:
                return JSONResponse(
                    status_code=exc.status_code, content={"detail": exc.detail}
                )
            if (
                session["must_change_password"]
                and route_key not in password_change_routes
            ):
                return JSONResponse(
                    status_code=403, content={"detail": "Password change required"}
                )
            request.state.session = session
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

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
    app.add_middleware(BasePathMiddleware, base_path=base_path)
    return app


configure_logging()
app = create_app(
    config_value("PUBLIC_BASE_URL", "http://localhost:8000") or "http://localhost:8000"
)
