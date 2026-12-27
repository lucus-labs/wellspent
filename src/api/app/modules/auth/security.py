import hashlib
import hmac
import secrets
import ssl
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from ipaddress import IPv6Address, ip_address, ip_network
from typing import Any
from urllib.parse import urlsplit

import httpx
import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException, Request, Response
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from zxcvbn import zxcvbn  # type: ignore[import-untyped]

SESSION_COOKIE = "wellspent_session"
PREAUTH_COOKIE = "wellspent_preauth"
PASSWORD_HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
MINIMUM_PASSWORD_SCORE = 3
ZXCVBN_MAX_LENGTH = 72
PUBLISHED_DATABASE_PASSWORDS = frozenset({"wellspent", "replace-me"})
RATE_LIMIT_WINDOW = timedelta(minutes=15)


@dataclass(frozen=True)
class SecuritySettings:
    mode: str
    public_url: str
    base_path: str
    database_url: str
    csrf_secret: bytes
    idle_seconds: int
    absolute_seconds: int
    oidc_issuer: str | None
    oidc_client_id: str | None
    oidc_client_secret: str | None
    oidc_ca: str | None = None

    @property
    def cookie_path(self) -> str:
        return f"{self.base_path}/" if self.base_path else "/"

    @property
    def origin(self) -> str:
        parsed = urlsplit(self.public_url)
        return f"{parsed.scheme}://{parsed.netloc}"

    @property
    def local_enabled(self) -> bool:
        return self.mode in {"local", "both"}

    @property
    def oidc_enabled(self) -> bool:
        return self.mode in {"oidc", "both"}

    @property
    def session_methods(self) -> list[str]:
        enabled = {"local": self.local_enabled, "oidc": self.oidc_enabled}
        return [method for method, is_enabled in enabled.items() if is_enabled]


def uses_published_database_password(database_url: str) -> bool:
    try:
        password = conninfo_to_dict(database_url).get("password")
    except psycopg.ProgrammingError as exc:
        raise ValueError("DATABASE_URL is not a valid connection URL") from exc
    return password in PUBLISHED_DATABASE_PASSWORDS


def oidc_ssl_context(ca_pem: str) -> ssl.SSLContext:
    """Trust an additional private CA alongside the bundled public ones."""
    context = httpx.create_ssl_context(trust_env=False)
    try:
        context.load_verify_locations(cadata=ca_pem)
    except (ssl.SSLError, ValueError) as exc:
        raise ValueError("OIDC_CA must contain PEM certificates") from exc
    return context


def build_settings(
    config_value: Any, public_url: str, base_path: str
) -> SecuritySettings:
    mode = config_value("AUTH_MODE", "disabled")
    if mode not in {"disabled", "local", "oidc", "both"}:
        raise ValueError("AUTH_MODE must be disabled, local, oidc, or both")
    database_url = config_value("DATABASE_URL", "") or ""
    secret = (config_value("AUTH_CSRF_SECRET", "") or "").encode("utf-8")
    idle_seconds = int(config_value("AUTH_IDLE_SECONDS", "1800"))
    absolute_seconds = int(config_value("AUTH_ABSOLUTE_SECONDS", "43200"))
    if idle_seconds <= 0 or absolute_seconds <= 0 or idle_seconds > absolute_seconds:
        raise ValueError("Invalid session expiration configuration")
    issuer = config_value("OIDC_ISSUER")
    client_id = config_value("OIDC_CLIENT_ID")
    client_secret = config_value("OIDC_CLIENT_SECRET")
    oidc_ca = config_value("OIDC_CA") or None
    if mode != "disabled":
        if urlsplit(public_url).scheme != "https":
            raise ValueError("Authentication requires an HTTPS PUBLIC_BASE_URL")
        if not database_url or len(secret) < 32:
            raise ValueError("DATABASE_URL and a 32-byte AUTH_CSRF_SECRET are required")
        if uses_published_database_password(database_url):
            raise ValueError(
                "Authentication requires a private database password; "
                "DATABASE_URL uses a published development default"
            )
    if mode in {"oidc", "both"} and (not issuer or not client_id or not client_secret):
        raise ValueError("OIDC requires an HTTPS issuer, client ID and client secret")
    if issuer and mode in {"oidc", "both"}:
        try:
            parsed_issuer = urlsplit(issuer)
            invalid_issuer = (
                parsed_issuer.scheme != "https"
                or not parsed_issuer.hostname
                or parsed_issuer.username is not None
                or parsed_issuer.password is not None
                or parsed_issuer.query
                or parsed_issuer.fragment
                or parsed_issuer.port == 0
                or any(
                    ord(char) <= 32 or ord(char) == 127 or char == "\\"
                    for char in issuer
                )
            )
        except ValueError as exc:
            raise ValueError(
                "OIDC_ISSUER must be an absolute HTTPS issuer URL"
            ) from exc
        if invalid_issuer:
            raise ValueError("OIDC_ISSUER must be an absolute HTTPS issuer URL")
        if oidc_ca:
            oidc_ssl_context(oidc_ca)
    return SecuritySettings(
        mode=mode,
        public_url=public_url.rstrip("/"),
        base_path=base_path,
        database_url=database_url,
        csrf_secret=secret,
        idle_seconds=idle_seconds,
        absolute_seconds=absolute_seconds,
        oidc_issuer=issuer,
        oidc_client_id=client_id,
        oidc_client_secret=client_secret,
        oidc_ca=oidc_ca,
    )


def db_connect(settings: SecuritySettings) -> Any:
    return psycopg.connect(settings.database_url, row_factory=dict_row)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def now() -> datetime:
    return datetime.now(UTC)


def canonical_username(username: str) -> str:
    username = unicodedata.normalize("NFC", username).strip()
    if not username or len(username) > 128 or not username.isprintable():
        raise ValueError("Invalid username")
    return username


def client_bucket(request: Request) -> str:
    """Identify a client for throttling, treating an IPv6 /64 as one client."""
    host = request.client.host if request.client else "unknown"
    try:
        address = ip_address(host)
    except ValueError:
        return host
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(ip_network((address, 64), strict=False))
    return str(address)


def hash_password(password: str, user_inputs: tuple[str, ...] = ()) -> str:
    if len(password) < 15 or len(password) > 256:
        raise ValueError("Password must contain 15 to 256 characters")
    strength = zxcvbn(password[:ZXCVBN_MAX_LENGTH], user_inputs=list(user_inputs))
    if strength["score"] < MINIMUM_PASSWORD_SCORE:
        raise ValueError(
            "Password is too easy to guess; use a longer or less predictable phrase"
        )
    return PASSWORD_HASHER.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return bool(PASSWORD_HASHER.verify(stored_hash, password))
    except VerifyMismatchError:
        return False


def preauth_csrf(secret: bytes, cookie: str) -> str:
    return hmac.new(secret, cookie.encode("ascii"), hashlib.sha256).hexdigest()


def set_cookie(
    response: Response, settings: SecuritySettings, name: str, value: str
) -> None:
    response.set_cookie(
        name,
        value,
        secure=True,
        httponly=True,
        samesite="lax",
        path=settings.cookie_path,
    )


def check_origin(request: Request, settings: SecuritySettings) -> None:
    try:
        origin = urlsplit(request.headers.get("origin", ""))
        expected = urlsplit(settings.origin)
        matches = (
            origin.scheme == expected.scheme
            and origin.hostname == expected.hostname
            and (origin.port if origin.port is not None else 443)
            == (expected.port if expected.port is not None else 443)
            and not origin.path
            and not origin.query
            and not origin.fragment
            and origin.username is None
            and origin.password is None
        )
    except ValueError:
        matches = False
    if not matches:
        raise HTTPException(status_code=403, detail="Invalid request origin")


def check_preauth(request: Request, settings: SecuritySettings) -> None:
    check_origin(request, settings)
    cookie = request.cookies.get(PREAUTH_COOKIE, "")
    supplied = request.headers.get("x-csrf-token", "")
    if (
        not cookie.isascii()
        or not supplied.isascii()
        or not cookie
        or not hmac.compare_digest(preauth_csrf(settings.csrf_secret, cookie), supplied)
    ):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")


def purge_expired(settings: SecuritySettings) -> None:
    timestamp = now()
    expired = (
        ("auth_session", "id_hash", "absolute_expires_at", timestamp),
        (
            "auth_session",
            "id_hash",
            "last_seen_at",
            timestamp - timedelta(seconds=settings.idle_seconds),
        ),
        ("oidc_link_request", "id", "expires_at", timestamp),
        (
            "auth_rate_limit",
            "bucket",
            "window_start",
            timestamp - RATE_LIMIT_WINDOW,
        ),
    )
    with db_connect(settings) as connection:
        for table, key, column, cutoff in expired:
            # Skipping locked rows keeps concurrent sign-ins from deadlocking.
            connection.execute(
                sql.SQL(
                    """DELETE FROM {table} WHERE {key} IN (
                         SELECT {key} FROM {table} WHERE {column} <= %s
                         FOR UPDATE SKIP LOCKED)"""
                ).format(
                    table=sql.Identifier(table),
                    key=sql.Identifier(key),
                    column=sql.Identifier(column),
                ),
                (cutoff,),
            )


def create_session(
    settings: SecuritySettings,
    user_id: Any,
    response: Response,
    auth_method: str,
    previous_session: str = "",
    authenticated_at: datetime | None = None,
    *,
    confirm_credential: Callable[[Any], None],
) -> str:
    """Insert a session if its credential is still valid.

    confirm_credential runs in the inserting transaction. It must lock the row
    that proves the credential and raise if the credential has been revoked.
    """
    raw = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    purge_expired(settings)
    timestamp = now()
    with db_connect(settings) as connection:
        confirm_credential(connection)
        if (
            previous_session
            and previous_session.isascii()
            and len(previous_session) <= 256
        ):
            connection.execute(
                "DELETE FROM auth_session WHERE id_hash = %s",
                (digest(previous_session),),
            )
        connection.execute(
            """INSERT INTO auth_session
               (id_hash, user_id, csrf_token, created_at, last_seen_at,
                absolute_expires_at, authenticated_at, auth_method)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                digest(raw),
                user_id,
                csrf,
                timestamp,
                timestamp,
                timestamp + timedelta(seconds=settings.absolute_seconds),
                min(authenticated_at, timestamp) if authenticated_at else timestamp,
                auth_method,
            ),
        )
    set_cookie(response, settings, SESSION_COOKIE, raw)
    return csrf


def current_session(request: Request, settings: SecuritySettings) -> dict[str, Any]:
    raw = request.cookies.get(SESSION_COOKIE, "")
    if not raw or len(raw) > 256 or not raw.isascii():
        raise HTTPException(status_code=401, detail="Authentication required")
    timestamp = now()
    with db_connect(settings) as connection:
        result = connection.execute(
            """UPDATE auth_session AS s
               SET last_seen_at = GREATEST(s.last_seen_at, %s)
               FROM app_user AS u
               WHERE s.id_hash = %s AND s.user_id = u.id AND u.active
                 AND s.absolute_expires_at > %s
                 AND s.last_seen_at > %s
                 AND s.auth_method = ANY(%s)
               RETURNING s.id_hash, s.csrf_token, s.created_at, s.authenticated_at,
                         u.id, u.username, u.email, u.is_admin,
                         u.must_change_password AND s.auth_method = 'local'
                           AS must_change_password,
                         u.household_id""",
            (
                timestamp,
                digest(raw),
                timestamp,
                timestamp - timedelta(seconds=settings.idle_seconds),
                settings.session_methods,
            ),
        ).fetchone()
    if result is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return dict(result)


def check_session_csrf(
    request: Request, settings: SecuritySettings, session: dict[str, Any]
) -> None:
    check_origin(request, settings)
    supplied = request.headers.get("x-csrf-token", "")
    if not supplied.isascii() or not hmac.compare_digest(
        session["csrf_token"], supplied
    ):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")


def require_admin(session: dict[str, Any], *, recent: bool = True) -> None:
    if not session["is_admin"] or session["must_change_password"]:
        raise HTTPException(status_code=403, detail="Administrator access required")
    if recent:
        require_recent_authentication(session)


def require_recent_authentication(session: dict[str, Any]) -> None:
    if session["authenticated_at"] <= now() - timedelta(minutes=5):
        raise HTTPException(
            status_code=403, detail="Sign in again before this operation"
        )
