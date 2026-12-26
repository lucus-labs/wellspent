import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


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
    app = FastAPI(title="wellspent API")
    app.add_middleware(BasePathMiddleware, base_path=base_path)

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

    return app


app = create_app(
    config_value("PUBLIC_BASE_URL", "http://localhost:8000") or "http://localhost:8000"
)
