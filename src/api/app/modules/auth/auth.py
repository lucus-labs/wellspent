import logging
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from app.modules.auth.oidc import OIDCClient, OIDCError
from app.modules.auth.security import (
    PASSWORD_HASHER,
    PREAUTH_COOKIE,
    RATE_LIMIT_WINDOW,
    SESSION_COOKIE,
    SecuritySettings,
    canonical_username,
    check_preauth,
    check_session_csrf,
    client_bucket,
    create_session,
    digest,
    hash_password,
    now,
    oidc_ssl_context,
    preauth_csrf,
    require_admin,
    require_recent_authentication,
    set_cookie,
    verify_password,
)
from app.modules.database.connection import db_connect

logger = logging.getLogger("wellspent.auth")
LINK_REQUEST_LIFETIME = {"link": timedelta(minutes=15), "access": timedelta(hours=24)}
DUMMY_PASSWORD_HASH = PASSWORD_HASHER.hash(secrets.token_urlsafe(32))


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(max_length=256)


class PasswordInput(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class UserInput(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    email: str | None = Field(default=None, max_length=254)
    password: str | None = Field(default=None, max_length=256)
    is_admin: bool = False


class ResetInput(BaseModel):
    password: str = Field(max_length=256)


class EmailInput(BaseModel):
    email: str | None = Field(default=None, max_length=254)
    verified: bool = False


class ApprovalInput(BaseModel):
    user_id: UUID


class IdentityInput(BaseModel):
    issuer: str = Field(min_length=1, max_length=2048)
    subject: str = Field(min_length=1, max_length=255)


class CallbackError(Exception):
    """A failed provider callback, reported to the browser as a fixed code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def canonical_email(email: str) -> str:
    email = email.strip().lower()
    if not email.isascii() or not re.fullmatch(r"[^@\s]+@[^@\s]+", email):
        raise ValueError("Invalid email address")
    return email


def claimed_text(value: object) -> str | None:
    """Reduce an untrusted provider claim to short, printable display text."""
    if not isinstance(value, str):
        return None
    text = "".join(char for char in value if char.isprintable()).strip()
    return text[:254] or None


def validated_username(username: str) -> str:
    try:
        return canonical_username(username)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def validated_password(password: str, username: str) -> str:
    try:
        return hash_password(password, (username,))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def session_for(request: Request) -> dict[str, Any]:
    return dict(request.state.session)


def update_rate_limit(settings: SecuritySettings, key: str, limit: int) -> bool:
    timestamp = now()
    with db_connect(settings) as connection:
        row = connection.execute(
            """INSERT INTO auth_rate_limit (bucket, attempts, window_start)
               VALUES (%s, 1, %s)
               ON CONFLICT (bucket) DO UPDATE SET
                 attempts = CASE WHEN auth_rate_limit.window_start <= %s
                                 THEN 1 ELSE auth_rate_limit.attempts + 1 END,
                 window_start = CASE WHEN auth_rate_limit.window_start <= %s
                                     THEN %s ELSE auth_rate_limit.window_start END
               RETURNING attempts""",
            (
                digest(key),
                timestamp,
                timestamp - RATE_LIMIT_WINDOW,
                timestamp - RATE_LIMIT_WINDOW,
                timestamp,
            ),
        ).fetchone()
    return bool(row and row["attempts"] <= limit)


def clear_rate_limit(settings: SecuritySettings, key: str) -> None:
    with db_connect(settings) as connection:
        connection.execute(
            "DELETE FROM auth_rate_limit WHERE bucket = %s", (digest(key),)
        )


def oidc_client(settings: SecuritySettings) -> OIDCClient:
    if not settings.oidc_enabled:
        raise HTTPException(status_code=404, detail="OIDC is not enabled")
    assert (
        settings.oidc_issuer and settings.oidc_client_id and settings.oidc_client_secret
    )
    return OIDCClient(
        settings.oidc_issuer,
        settings.oidc_client_id,
        settings.oidc_client_secret,
        f"{settings.public_url}/api/auth/oidc/callback",
        oidc_ssl_context(settings.oidc_ca) if settings.oidc_ca else None,
    )


def login_allowed(settings: SecuritySettings, username: str, client: str) -> bool:
    """Throttle guessing without letting one client lock an account for everyone.

    Checks stop at the first exhausted bucket, so a blocked client cannot keep
    spending the account-wide allowance.
    """
    account = username.lower()
    return (
        update_rate_limit(settings, f"peer:{client}", 30)
        and update_rate_limit(settings, f"account-peer:{account}:{client}", 5)
        and update_rate_limit(settings, f"account:{account}", 50)
    )


def upgrade_password_hash(
    settings: SecuritySettings, user_id: UUID, password: str, stored: str
) -> None:
    if not PASSWORD_HASHER.check_needs_rehash(stored):
        return
    with db_connect(settings) as connection:
        connection.execute(
            "UPDATE app_user SET password_hash = %s WHERE id = %s AND password_hash = %s",
            (PASSWORD_HASHER.hash(password), user_id, stored),
        )


def confirm_password(
    connection: Any, user_id: UUID, password: str, verified_hash: str
) -> None:
    # A shared lock waits for a password change without queueing other sign-ins.
    user = connection.execute(
        "SELECT password_hash, active FROM app_user WHERE id = %s FOR SHARE",
        (user_id,),
    ).fetchone()
    # The hash also changes when another sign-in upgrades its parameters.
    if (
        not user
        or not user["active"]
        or not user["password_hash"]
        or (
            user["password_hash"] != verified_hash
            and not verify_password(password, user["password_hash"])
        )
    ):
        logger.info("Local sign-in failed")
        raise HTTPException(status_code=401, detail="Invalid username or password")


def confirm_identity(connection: Any, user_id: UUID, claims: dict[str, Any]) -> None:
    if not connection.execute(
        """SELECT 1 FROM oidc_identity
           WHERE issuer = %s AND subject = %s AND user_id = %s FOR SHARE""",
        (claims["iss"], claims["sub"], user_id),
    ).fetchone():
        raise CallbackError("not_authorized")


def record_link_request(
    settings: SecuritySettings,
    transaction: dict[str, Any],
    claims: dict[str, Any],
) -> None:
    issuer, subject = claims["iss"], claims["sub"]
    timestamp = now()
    with db_connect(settings) as connection:
        if connection.execute(
            "SELECT 1 FROM oidc_identity WHERE issuer = %s AND subject = %s",
            (issuer, subject),
        ).fetchone():
            raise CallbackError("already_linked")
        connection.execute(
            """DELETE FROM oidc_link_request
               WHERE issuer = %s AND subject = %s AND NOT consumed""",
            (issuer, subject),
        )
        connection.execute(
            """INSERT INTO oidc_link_request
               (id, issuer, subject, created_at, expires_at, requester_id,
                claimed_name, claimed_email)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                uuid4(),
                issuer,
                subject,
                timestamp,
                timestamp + LINK_REQUEST_LIFETIME[transaction["purpose"]],
                transaction["requester_id"],
                claimed_text(claims.get("preferred_username"))
                or claimed_text(claims.get("name")),
                claimed_text(claims.get("email")),
            ),
        )
    logger.info(
        "OIDC link requested by %s",
        f"user {transaction['requester_id']}"
        if transaction["requester_id"]
        else "someone without an account session",
    )


def match_identity(settings: SecuritySettings, claims: dict[str, Any]) -> UUID:
    """Return the active account for an identity, auto-linking only when safe."""
    issuer, subject = claims["iss"], claims["sub"]
    with db_connect(settings) as connection:
        linked = connection.execute(
            """SELECT u.id, u.active FROM oidc_identity i
               JOIN app_user u ON u.id = i.user_id
               WHERE i.issuer = %s AND i.subject = %s""",
            (issuer, subject),
        ).fetchone()
        if linked:
            if not linked["active"]:
                raise CallbackError("not_authorized")
            return linked["id"]
        if claims.get("email_verified") is not True or not isinstance(
            claims.get("email"), str
        ):
            raise CallbackError("not_authorized")
        try:
            email = canonical_email(claims["email"])
        except ValueError:
            raise CallbackError("not_authorized") from None
        user = connection.execute(
            """SELECT id FROM app_user WHERE active AND email_verified
               AND lower(email) = %s FOR UPDATE""",
            (email,),
        ).fetchone()
        if not user:
            raise CallbackError("not_authorized")
        # The row lock above serializes this check with other links to the account.
        if connection.execute(
            "SELECT 1 FROM oidc_identity WHERE user_id = %s", (user["id"],)
        ).fetchone():
            logger.warning(
                "Automatic link refused: user %s already has an identity", user["id"]
            )
            raise CallbackError("not_authorized")
        try:
            connection.execute(
                "INSERT INTO oidc_identity (issuer, subject, user_id) VALUES (%s, %s, %s)",
                (issuer, subject, user["id"]),
            )
        except psycopg.errors.UniqueViolation:
            raise CallbackError("not_authorized") from None
        logger.info("OIDC identity automatically linked to user %s", user["id"])
        return user["id"]


def create_auth_router(settings: SecuritySettings) -> APIRouter:
    router = APIRouter()

    @router.get("/api/auth/config")
    def auth_config() -> dict[str, bool]:
        return {"local": settings.local_enabled, "oidc": settings.oidc_enabled}

    @router.get("/api/auth/csrf")
    def csrf() -> JSONResponse:
        if settings.mode == "disabled":
            raise HTTPException(
                status_code=503, detail="Authentication is not configured"
            )
        raw = secrets.token_urlsafe(32)
        response = JSONResponse({"csrf_token": preauth_csrf(settings.csrf_secret, raw)})
        set_cookie(response, settings, PREAUTH_COOKIE, raw)
        return response

    @router.post("/api/auth/login")
    def login(
        payload: LoginInput, request: Request, response: Response
    ) -> dict[str, str]:
        if not settings.local_enabled:
            raise HTTPException(
                status_code=404, detail="Local authentication is not enabled"
            )
        check_preauth(request, settings)
        username = validated_username(payload.username)
        client = client_bucket(request)
        if not login_allowed(settings, username, client):
            logger.warning("Local sign-in throttled")
            raise HTTPException(
                status_code=429, detail="Sign-in temporarily unavailable"
            )
        with db_connect(settings) as connection:
            user = connection.execute(
                """SELECT id, password_hash, active FROM app_user WHERE username = %s""",
                (username,),
            ).fetchone()
        stored = (
            user["password_hash"]
            if user and user["password_hash"]
            else DUMMY_PASSWORD_HASH
        )
        valid = verify_password(payload.password, stored)
        if not user or not user["active"] or not user["password_hash"] or not valid:
            logger.info("Local sign-in failed")
            raise HTTPException(status_code=401, detail="Invalid username or password")
        create_session(
            settings,
            user["id"],
            response,
            "local",
            request.cookies.get(SESSION_COOKIE, ""),
            confirm_credential=lambda connection: confirm_password(
                connection, user["id"], payload.password, stored
            ),
        )
        upgrade_password_hash(settings, user["id"], payload.password, stored)
        clear_rate_limit(settings, f"account-peer:{username.lower()}:{client}")
        logger.info("Local sign-in succeeded for user %s", user["id"])
        return {"status": "ok"}

    @router.get("/api/auth/session")
    def session(request: Request) -> dict[str, Any]:
        current = session_for(request)
        return {
            "user": {
                key: current[key]
                for key in ("id", "username", "is_admin", "must_change_password")
            },
            "csrf_token": current["csrf_token"],
        }

    @router.post("/api/auth/logout")
    def logout(request: Request, response: Response) -> dict[str, str]:
        current = session_for(request)
        check_session_csrf(request, settings, current)
        with db_connect(settings) as connection:
            connection.execute(
                "DELETE FROM auth_session WHERE id_hash = %s", (current["id_hash"],)
            )
        response.delete_cookie(
            SESSION_COOKIE,
            path=settings.cookie_path,
            secure=True,
            httponly=True,
            samesite="lax",
        )
        logger.info("Session revoked for user %s", current["id"])
        return {"status": "ok"}

    @router.post("/api/auth/password")
    def change_password(
        payload: PasswordInput, request: Request, response: Response
    ) -> dict[str, str]:
        current = session_for(request)
        check_session_csrf(request, settings, current)
        account_ok = update_rate_limit(settings, f"password:{current['id']}", 5)
        peer_ok = update_rate_limit(
            settings, f"password-peer:{client_bucket(request)}", 30
        )
        if not account_ok or not peer_ok:
            raise HTTPException(
                status_code=429, detail="Password change temporarily unavailable"
            )
        with db_connect(settings) as connection:
            row = connection.execute(
                "SELECT password_hash FROM app_user WHERE id = %s FOR UPDATE",
                (current["id"],),
            ).fetchone()
            if (
                not row
                or not row["password_hash"]
                or not verify_password(payload.current_password, row["password_hash"])
            ):
                raise HTTPException(
                    status_code=403, detail="Current password is incorrect"
                )
            password_hash = validated_password(
                payload.new_password, current["username"]
            )
            connection.execute(
                "UPDATE app_user SET password_hash = %s, must_change_password = false WHERE id = %s",
                (password_hash, current["id"]),
            )
            connection.execute(
                "DELETE FROM auth_session WHERE user_id = %s", (current["id"],)
            )
        response.delete_cookie(
            SESSION_COOKIE,
            path=settings.cookie_path,
            secure=True,
            httponly=True,
            samesite="lax",
        )
        logger.info("Password changed for user %s", current["id"])
        clear_rate_limit(settings, f"password:{current['id']}")
        return {"status": "ok"}

    @router.get("/api/household")
    def household(request: Request) -> dict[str, Any]:
        current = session_for(request)
        with db_connect(settings) as connection:
            row = connection.execute(
                "SELECT id, name FROM household WHERE id = %s",
                (current["household_id"],),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=403, detail="Household access denied")
        return dict(row)

    @router.get("/api/admin/users")
    def users(request: Request) -> list[dict[str, Any]]:
        current = session_for(request)
        require_admin(current, recent=False)
        with db_connect(settings) as connection:
            rows = connection.execute(
                """SELECT u.id, u.username, u.email, u.email_verified, u.is_admin,
                     u.active,
                     COALESCE(
                       json_agg(json_build_object('issuer', i.issuer,
                                                  'subject', i.subject)
                                ORDER BY i.issuer, i.subject)
                         FILTER (WHERE i.subject IS NOT NULL), '[]') AS identities
                   FROM app_user u LEFT JOIN oidc_identity i ON i.user_id = u.id
                   WHERE u.household_id = %s GROUP BY u.id ORDER BY u.username""",
                (current["household_id"],),
            ).fetchall()
        return [dict(row) for row in rows]

    @router.post("/api/admin/users")
    def add_user(payload: UserInput, request: Request) -> dict[str, str]:
        current = session_for(request)
        check_session_csrf(request, settings, current)
        require_admin(current)
        username = validated_username(payload.username)
        try:
            email = canonical_email(payload.email) if payload.email else None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if settings.local_enabled and not payload.password:
            raise HTTPException(status_code=422, detail="A local password is required")
        password_hash = (
            validated_password(payload.password, username) if payload.password else None
        )
        user_id = uuid4()
        try:
            with db_connect(settings) as connection:
                connection.execute(
                    """INSERT INTO app_user
                       (id, username, email, email_verified, password_hash, is_admin,
                        household_id, must_change_password)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        user_id,
                        username,
                        email,
                        email is not None,
                        password_hash,
                        payload.is_admin,
                        current["household_id"],
                        password_hash is not None,
                    ),
                )
        except psycopg.errors.UniqueViolation as exc:
            raise HTTPException(
                status_code=409, detail="User or verified email already exists"
            ) from exc
        logger.info("User %s created by administrator %s", user_id, current["id"])
        return {"id": str(user_id)}

    @router.post("/api/admin/users/{user_id}/reset")
    def reset_password(
        user_id: UUID, payload: ResetInput, request: Request
    ) -> dict[str, str]:
        if not settings.local_enabled:
            raise HTTPException(
                status_code=404, detail="Local authentication is not enabled"
            )
        current = session_for(request)
        check_session_csrf(request, settings, current)
        require_admin(current)
        with db_connect(settings) as connection:
            target = connection.execute(
                """SELECT username FROM app_user
                   WHERE id = %s AND household_id = %s AND active FOR UPDATE""",
                (user_id, current["household_id"]),
            ).fetchone()
            if not target:
                raise HTTPException(status_code=404, detail="User not found")
            password_hash = validated_password(payload.password, target["username"])
            connection.execute(
                """UPDATE app_user SET password_hash = %s, must_change_password = true
                   WHERE id = %s""",
                (password_hash, user_id),
            )
            connection.execute(
                "DELETE FROM auth_session WHERE user_id = %s", (user_id,)
            )
        logger.info(
            "Password reset for user %s by administrator %s", user_id, current["id"]
        )
        return {"status": "ok"}

    @router.post("/api/admin/users/{user_id}/email")
    def set_email(
        user_id: UUID, payload: EmailInput, request: Request
    ) -> dict[str, str]:
        current = session_for(request)
        check_session_csrf(request, settings, current)
        require_admin(current)
        try:
            email = canonical_email(payload.email) if payload.email else None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if payload.verified and email is None:
            raise HTTPException(status_code=422, detail="A verified email is required")
        try:
            with db_connect(settings) as connection:
                updated = connection.execute(
                    """UPDATE app_user SET email = %s, email_verified = %s
                       WHERE id = %s AND household_id = %s AND active RETURNING id""",
                    (email, payload.verified, user_id, current["household_id"]),
                ).fetchone()
                if not updated:
                    raise HTTPException(status_code=404, detail="User not found")
                connection.execute(
                    "DELETE FROM auth_session WHERE user_id = %s", (user_id,)
                )
        except psycopg.errors.UniqueViolation as exc:
            raise HTTPException(
                status_code=409, detail="Verified email already exists"
            ) from exc
        logger.info(
            "Matching email changed for user %s by administrator %s",
            user_id,
            current["id"],
        )
        return {"status": "ok"}

    @router.post("/api/admin/users/{user_id}/disable")
    def disable_user(user_id: UUID, request: Request) -> dict[str, str]:
        current = session_for(request)
        check_session_csrf(request, settings, current)
        require_admin(current)
        with db_connect(settings) as connection:
            connection.execute("SELECT pg_advisory_xact_lock(750395812)")
            user = connection.execute(
                """SELECT id, is_admin FROM app_user
                   WHERE id = %s AND household_id = %s AND active FOR UPDATE""",
                (user_id, current["household_id"]),
            ).fetchone()
            if not user:
                raise HTTPException(status_code=404, detail="User not found")
            if user["is_admin"]:
                count = connection.execute(
                    "SELECT count(*) AS count FROM app_user WHERE is_admin AND active AND household_id = %s",
                    (current["household_id"],),
                ).fetchone()
                if count and count["count"] <= 1:
                    raise HTTPException(
                        status_code=409, detail="Cannot disable the last administrator"
                    )
            connection.execute(
                "UPDATE app_user SET active = false WHERE id = %s", (user_id,)
            )
            connection.execute(
                "DELETE FROM auth_session WHERE user_id = %s", (user_id,)
            )
        logger.info("User %s disabled by administrator %s", user_id, current["id"])
        return {"status": "ok"}

    @router.post("/api/admin/users/{user_id}/identities/unlink")
    def unlink_identity(
        user_id: UUID, payload: IdentityInput, request: Request
    ) -> dict[str, str]:
        current = session_for(request)
        check_session_csrf(request, settings, current)
        require_admin(current)
        with db_connect(settings) as connection:
            connection.execute("SELECT pg_advisory_xact_lock(750395812)")
            removed = connection.execute(
                """DELETE FROM oidc_identity i USING app_user u
                   WHERE u.id = i.user_id AND u.id = %s AND u.household_id = %s
                     AND i.issuer = %s AND i.subject = %s RETURNING u.id""",
                (user_id, current["household_id"], payload.issuer, payload.subject),
            ).fetchone()
            if not removed:
                raise HTTPException(status_code=404, detail="Identity not found")
            if not connection.execute(
                """SELECT 1 FROM app_user u
                   WHERE u.household_id = %s AND u.is_admin AND u.active
                     AND ((%s AND u.password_hash IS NOT NULL) OR
                          (%s AND EXISTS (SELECT 1 FROM oidc_identity i
                                          WHERE i.user_id = u.id)))
                   LIMIT 1""",
                (
                    current["household_id"],
                    settings.local_enabled,
                    settings.oidc_enabled,
                ),
            ).fetchone():
                raise HTTPException(
                    status_code=409,
                    detail="Cannot remove the last administrator's sign-in method",
                )
            # Otherwise the removed identity could match the email and relink itself.
            connection.execute(
                "UPDATE app_user SET email_verified = false WHERE id = %s", (user_id,)
            )
            connection.execute(
                "DELETE FROM auth_session WHERE user_id = %s", (user_id,)
            )
        logger.info(
            "OIDC identity unlinked from user %s by administrator %s",
            user_id,
            current["id"],
        )
        return {"status": "ok"}

    async def start_oidc(
        request: Request, purpose: str, requester_id: UUID | None = None
    ) -> JSONResponse:
        client = oidc_client(settings)
        if not update_rate_limit(settings, f"oidc-peer:{client_bucket(request)}", 30):
            raise HTTPException(
                status_code=429, detail="Sign-in temporarily unavailable"
            )
        raw = secrets.token_urlsafe(32)
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        timestamp = now()
        try:
            url = await client.authorization_url(state, nonce, verifier)
        except OIDCError as exc:
            raise HTTPException(
                status_code=502, detail="Identity provider unavailable"
            ) from exc
        with db_connect(settings) as connection:
            connection.execute(
                "DELETE FROM auth_transaction WHERE expires_at <= %s", (timestamp,)
            )
            connection.execute(
                """INSERT INTO auth_transaction
                   (id_hash, state, nonce, code_verifier, purpose, created_at,
                    expires_at, requester_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    digest(raw),
                    state,
                    nonce,
                    verifier,
                    purpose,
                    timestamp,
                    timestamp + timedelta(minutes=5),
                    requester_id,
                ),
            )
        response = JSONResponse({"url": url})
        set_cookie(response, settings, PREAUTH_COOKIE, raw)
        return response

    @router.post("/api/auth/oidc/start")
    async def oidc_start(request: Request) -> JSONResponse:
        check_preauth(request, settings)
        return await start_oidc(request, "login")

    @router.post("/api/auth/oidc/access/start")
    async def access_start(request: Request) -> JSONResponse:
        check_preauth(request, settings)
        return await start_oidc(request, "access")

    @router.post("/api/auth/oidc/link/start")
    async def link_start(request: Request) -> JSONResponse:
        current = session_for(request)
        check_session_csrf(request, settings, current)
        require_recent_authentication(current)
        return await start_oidc(request, "link", current["id"])

    async def complete_oidc(
        request: Request, client: OIDCClient, state: str, code: str
    ) -> Response:
        raw = request.cookies.get(PREAUTH_COOKIE, "")
        if not raw or not state.isprintable() or not state or not code:
            raise CallbackError("invalid_response")
        with db_connect(settings) as connection:
            transaction = connection.execute(
                """DELETE FROM auth_transaction
                   WHERE id_hash = %s AND state = %s AND expires_at > %s
                   RETURNING nonce, code_verifier, purpose, requester_id""",
                (digest(raw), state, now()),
            ).fetchone()
        if not transaction:
            raise CallbackError("invalid_response")
        try:
            claims = await client.exchange(
                code, transaction["nonce"], transaction["code_verifier"]
            )
        except OIDCError as exc:
            raise CallbackError("provider_failed") from exc
        if (
            claims.get("iss") != settings.oidc_issuer
            or not isinstance(claims.get("sub"), str)
            or not claims["sub"]
        ):
            raise CallbackError("not_authorized")
        if transaction["purpose"] in LINK_REQUEST_LIFETIME:
            record_link_request(settings, transaction, claims)
            return RedirectResponse(
                f"{settings.public_url}/?auth_notice=link_requested", status_code=303
            )
        if transaction["purpose"] != "login":
            raise CallbackError("invalid_response")
        user_id = match_identity(settings, claims)
        response = RedirectResponse(f"{settings.public_url}/", status_code=303)
        create_session(
            settings,
            user_id,
            response,
            "oidc",
            request.cookies.get(SESSION_COOKIE, ""),
            authenticated_at=datetime.fromtimestamp(
                min(float(claims["auth_time"]), now().timestamp()), UTC
            ),
            confirm_credential=lambda connection: confirm_identity(
                connection, user_id, claims
            ),
        )
        logger.info("OIDC sign-in succeeded for user %s", user_id)
        return response

    @router.get("/api/auth/oidc/callback")
    async def oidc_callback(
        request: Request, state: str = "", code: str = "", error: str = ""
    ) -> Response:
        client = oidc_client(settings)
        try:
            if error:
                raise CallbackError("provider_failed")
            return await complete_oidc(request, client, state, code)
        except CallbackError as exc:
            logger.info("OIDC callback rejected: %s", exc.code)
            query = urlencode({"auth_error": exc.code})
            return RedirectResponse(f"{settings.public_url}/?{query}", status_code=303)

    @router.get("/api/admin/link-requests")
    def link_requests(request: Request) -> list[dict[str, Any]]:
        current = session_for(request)
        require_admin(current, recent=False)
        with db_connect(settings) as connection:
            rows = connection.execute(
                """SELECT r.id, r.issuer, r.subject, r.requester_id,
                     u.username AS requester, r.claimed_name, r.claimed_email
                   FROM oidc_link_request r
                   LEFT JOIN app_user u ON u.id = r.requester_id
                   WHERE NOT r.consumed AND r.expires_at > %s
                   ORDER BY r.created_at""",
                (now(),),
            ).fetchall()
        return [dict(row) for row in rows]

    @router.post("/api/admin/link-requests/{link_id}/approve")
    def approve_link(
        link_id: UUID, payload: ApprovalInput, request: Request
    ) -> dict[str, str]:
        current = session_for(request)
        check_session_csrf(request, settings, current)
        require_admin(current)
        try:
            with db_connect(settings) as connection:
                link = connection.execute(
                    """UPDATE oidc_link_request SET consumed = true
                       WHERE id = %s AND NOT consumed AND expires_at > %s
                       RETURNING issuer, subject""",
                    (link_id, now()),
                ).fetchone()
                if not link:
                    raise HTTPException(
                        status_code=404, detail="Link request not found"
                    )
                user = connection.execute(
                    """SELECT id FROM app_user WHERE id = %s AND household_id = %s
                       AND active FOR UPDATE""",
                    (payload.user_id, current["household_id"]),
                ).fetchone()
                if not user:
                    raise HTTPException(status_code=404, detail="User not found")
                connection.execute(
                    "INSERT INTO oidc_identity (issuer, subject, user_id) VALUES (%s, %s, %s)",
                    (link["issuer"], link["subject"], user["id"]),
                )
                connection.execute(
                    "DELETE FROM auth_session WHERE user_id = %s", (user["id"],)
                )
        except psycopg.errors.UniqueViolation as exc:
            raise HTTPException(
                status_code=409, detail="Identity already linked"
            ) from exc
        logger.info(
            "OIDC identity linked to user %s by administrator %s",
            payload.user_id,
            current["id"],
        )
        return {"status": "ok"}

    return router
