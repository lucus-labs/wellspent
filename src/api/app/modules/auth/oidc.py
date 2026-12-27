"""Confidential OIDC authorization-code client.

The caller owns one-time, browser-bound state, nonce and PKCE verifier storage.
The configured identity provider must be trusted: its discovery metadata can
direct authorization, token exchange and key retrieval to other HTTPS hosts.
Authorization requests allow reuse of IdP authentication at most 30 seconds old.
The signed authentication time must be at most 30 seconds old; a provider clock
up to 30 seconds ahead is accepted. Callers must use that authentication time,
clamped to the present, for any subsequent reauthentication deadline.
"""

import math
import re
import ssl
import time
from urllib.parse import parse_qsl, urlsplit

import httpx
from authlib.common.errors import AuthlibBaseError
from authlib.integrations.httpx_client import AsyncOAuth2Client
from authlib.jose import JsonWebToken
from authlib.oidc.core import CodeIDToken
from joserfc.errors import JoseError

_SIGNING_ALGORITHMS = frozenset(
    {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512"}
)
_VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}\Z")
_AUTHENTICATION_MAX_AGE_SECONDS = 30
_AUTHENTICATION_CLOCK_SKEW_SECONDS = 30
_AUTHORIZATION_PARAMETERS = frozenset(
    {
        "client_id",
        "response_type",
        "redirect_uri",
        "scope",
        "state",
        "nonce",
        "prompt",
        "max_age",
        "code_challenge",
        "code_challenge_method",
    }
)
_TOKEN_PARAMETERS = frozenset(
    {
        "grant_type",
        "code",
        "redirect_uri",
        "code_verifier",
        "client_id",
        "client_secret",
    }
)


class OIDCError(Exception):
    """A safe-to-report OIDC failure, without provider responses or credentials."""


class _InvalidOIDCData(ValueError):
    pass


def _validate_https_url(url: object, *, allow_query: bool = False) -> None:
    if (
        not isinstance(url, str)
        or not url
        or any(ord(char) <= 32 or ord(char) == 127 or char == "\\" for char in url)
    ):
        raise ValueError("Invalid HTTPS URL")
    try:
        parsed = urlsplit(url)
        port = parsed.port
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or "#" in url
            or port == 0
            or (parsed.query and not allow_query)
        ):
            raise ValueError("Invalid HTTPS URL")
    except ValueError:
        raise ValueError("Invalid HTTPS URL") from None


def _http_options() -> dict:
    return {
        "timeout": httpx.Timeout(10.0),
        "follow_redirects": False,
        "trust_env": False,
    }


def _required_string(value: object) -> bool:
    return isinstance(value, str) and bool(value)


def _require_success(response: httpx.Response) -> httpx.Response:
    response.raise_for_status()
    return response


class OIDCClient:
    def __init__(
        self,
        issuer: str,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        _validate_https_url(issuer)
        _validate_https_url(redirect_uri, allow_query=True)
        if not _required_string(client_id) or not _required_string(client_secret):
            raise ValueError("OIDC client credentials are required")
        self.issuer = issuer
        self.client_id = client_id
        self._client_secret = client_secret
        self.redirect_uri = redirect_uri
        self._ssl_context = ssl_context

    def _client_options(self) -> dict:
        return {**_http_options(), "verify": self._ssl_context or True}

    def _oauth_client(
        self, auth_method: str = "client_secret_basic"
    ) -> AsyncOAuth2Client:
        return AsyncOAuth2Client(
            client_id=self.client_id,
            client_secret=self._client_secret,
            redirect_uri=self.redirect_uri,
            scope="openid email profile",
            code_challenge_method="S256",
            token_endpoint_auth_method=auth_method,
            **self._client_options(),
        )

    async def _discovery(self) -> dict:
        url = self.issuer.rstrip("/") + "/.well-known/openid-configuration"
        async with httpx.AsyncClient(**self._client_options()) as client:
            response = await client.get(url)
            response.raise_for_status()
            try:
                metadata = response.json()
            except ValueError:
                raise _InvalidOIDCData("Invalid discovery JSON") from None
        if not isinstance(metadata, dict) or metadata.get("issuer") != self.issuer:
            raise _InvalidOIDCData("Invalid issuer metadata")
        for key in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
            try:
                _validate_https_url(metadata.get(key), allow_query=True)
            except ValueError:
                raise _InvalidOIDCData("Invalid endpoint URL") from None
        for key, reserved in (
            ("authorization_endpoint", _AUTHORIZATION_PARAMETERS),
            ("token_endpoint", _TOKEN_PARAMETERS),
        ):
            parameters = parse_qsl(
                urlsplit(metadata[key]).query, keep_blank_values=True
            )
            if any(name in reserved for name, _ in parameters):
                raise _InvalidOIDCData("Conflicting endpoint query parameter")
        algorithms = metadata.get("id_token_signing_alg_values_supported")
        if not isinstance(algorithms, list) or not any(
            isinstance(alg, str) and alg in _SIGNING_ALGORITHMS for alg in algorithms
        ):
            raise _InvalidOIDCData("No supported signing algorithm")
        methods = metadata.get("code_challenge_methods_supported")
        if not isinstance(methods, list) or "S256" not in methods:
            raise _InvalidOIDCData("PKCE S256 not supported")
        auth_methods = metadata.get(
            "token_endpoint_auth_methods_supported", ["client_secret_basic"]
        )
        if not isinstance(auth_methods, list) or not any(
            method in auth_methods
            for method in ("client_secret_basic", "client_secret_post")
        ):
            raise _InvalidOIDCData("No supported client authentication method")
        return metadata

    @staticmethod
    def _validate_inputs(nonce: str, code_verifier: str) -> None:
        if not _required_string(nonce) or not isinstance(code_verifier, str):
            raise _InvalidOIDCData("Invalid OIDC transaction")
        if not _VERIFIER.fullmatch(code_verifier):
            raise _InvalidOIDCData("Invalid OIDC transaction")

    async def authorization_url(
        self, state: str, nonce: str, code_verifier: str
    ) -> str:
        try:
            self._validate_inputs(nonce, code_verifier)
            if not _required_string(state):
                raise _InvalidOIDCData("Invalid OIDC transaction")
            metadata = await self._discovery()
            async with self._oauth_client() as client:
                url, _ = client.create_authorization_url(
                    metadata["authorization_endpoint"],
                    state=state,
                    nonce=nonce,
                    code_verifier=code_verifier,
                    max_age=_AUTHENTICATION_MAX_AGE_SECONDS,
                )
            return url
        except (
            _InvalidOIDCData,
            AuthlibBaseError,
            JoseError,
            httpx.HTTPError,
            httpx.InvalidURL,
        ):
            raise OIDCError("OIDC authorization failed") from None

    async def exchange(self, code: str, nonce: str, code_verifier: str) -> dict:
        try:
            self._validate_inputs(nonce, code_verifier)
            if not _required_string(code):
                raise _InvalidOIDCData("Invalid OIDC transaction")
            metadata = await self._discovery()
            methods = metadata.get(
                "token_endpoint_auth_methods_supported", ["client_secret_basic"]
            )
            auth_method = (
                "client_secret_basic"
                if "client_secret_basic" in methods
                else "client_secret_post"
            )
            async with self._oauth_client(auth_method) as client:
                client.register_compliance_hook(
                    "access_token_response", _require_success
                )
                try:
                    token = await client.fetch_token(
                        metadata["token_endpoint"],
                        grant_type="authorization_code",
                        code=code,
                        code_verifier=code_verifier,
                    )
                except (ValueError, TypeError, KeyError, OverflowError):
                    raise _InvalidOIDCData("Invalid token response") from None
            if not _required_string(token.get("id_token")) or not _required_string(
                token.get("access_token")
            ):
                raise _InvalidOIDCData("Invalid token response")
            async with httpx.AsyncClient(**self._client_options()) as client:
                response = await client.get(metadata["jwks_uri"])
                response.raise_for_status()
                try:
                    jwks = response.json()
                except ValueError:
                    raise _InvalidOIDCData("Invalid JWKS JSON") from None
            if (
                not isinstance(jwks, dict)
                or not isinstance(jwks.get("keys"), list)
                or not all(isinstance(key, dict) for key in jwks["keys"])
            ):
                raise _InvalidOIDCData("Invalid JWKS")
            algorithms = [
                alg
                for alg in metadata["id_token_signing_alg_values_supported"]
                if isinstance(alg, str) and alg in _SIGNING_ALGORITHMS
            ]
            try:
                claims = JsonWebToken(algorithms).decode(
                    token["id_token"],
                    jwks,
                    claims_cls=CodeIDToken,
                    claims_options={"iss": {"essential": True, "value": self.issuer}},
                    claims_params={
                        "client_id": self.client_id,
                        "nonce": nonce,
                        "access_token": token.get("access_token"),
                    },
                )
                claims.validate(leeway=_AUTHENTICATION_CLOCK_SKEW_SECONDS)
            except (ValueError, TypeError, KeyError, OverflowError):
                raise _InvalidOIDCData("Invalid ID token or JWKS") from None
            audiences = claims.get("aud")
            if audiences != self.client_id and audiences != [self.client_id]:
                raise _InvalidOIDCData("Untrusted audience")
            if not _required_string(claims.get("sub")) or not claims["sub"].isascii():
                raise _InvalidOIDCData("Invalid subject")
            if len(claims["sub"]) > 255:
                raise _InvalidOIDCData("Invalid subject")
            for name in ("iat", "exp", "auth_time"):
                value = claims.get(name)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise _InvalidOIDCData("Invalid token timestamp")
                try:
                    finite = math.isfinite(value)
                except OverflowError:
                    raise _InvalidOIDCData("Invalid token timestamp") from None
                if not finite:
                    raise _InvalidOIDCData("Invalid token timestamp")
            now = time.time()
            if claims["exp"] <= now:
                raise _InvalidOIDCData("Expired ID token")
            auth_time = claims["auth_time"]
            if (
                auth_time < 0
                or auth_time < now - _AUTHENTICATION_MAX_AGE_SECONDS
                or auth_time > now + _AUTHENTICATION_CLOCK_SKEW_SECONDS
            ):
                raise _InvalidOIDCData("Stale authentication")
            return dict(claims)
        except (
            _InvalidOIDCData,
            AuthlibBaseError,
            JoseError,
            httpx.HTTPError,
            httpx.InvalidURL,
        ):
            raise OIDCError("OIDC token exchange failed") from None
