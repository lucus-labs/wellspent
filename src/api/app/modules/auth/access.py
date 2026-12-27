"""Sign-in enforcement for every API route.

A route needs a session unless it is listed in PUBLIC_ROUTES, so a new route is
private by default.
"""

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.routing import Match

from app.modules.auth.security import (
    SecuritySettings,
    check_session_csrf,
    current_session,
)

PUBLIC_ROUTES = frozenset(
    {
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
)
PASSWORD_CHANGE_ROUTES = frozenset(
    {
        ("GET", "/api/auth/session"),
        ("POST", "/api/auth/password"),
        ("POST", "/api/auth/logout"),
    }
)
HEALTH_ROUTES = frozenset(
    {
        ("GET", "/health"),
        ("GET", "/ready"),
        ("GET", "/api/health"),
        ("GET", "/api/ready"),
    }
)


def enforce_sign_in(app: FastAPI, settings: SecuritySettings) -> None:
    base_path = settings.base_path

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
            and route_key not in HEALTH_ROUTES
            and request.url.scheme != "https"
        ):
            return JSONResponse(status_code=400, content={"detail": "HTTPS required"})
        if route_exists and route_key not in PUBLIC_ROUTES:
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
                and route_key not in PASSWORD_CHANGE_ROUTES
            ):
                return JSONResponse(
                    status_code=403, content={"detail": "Password change required"}
                )
            request.state.session = session
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
