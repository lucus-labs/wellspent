import asyncio
import base64
import hashlib
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from authlib.jose import JsonWebKey, JsonWebToken

from app.modules.auth import oidc

ISSUER = "https://id.example/tenant"
CLIENT_ID = "wellspent"
SECRET = "client-secret-do-not-log"
REDIRECT = "https://app.example/wellspent/api/auth/callback"
VERIFIER = "v" * 64
NONCE = "nonce"


@pytest.fixture
def provider(monkeypatch):
    private_key = JsonWebKey.generate_key(
        "RSA", 2048, {"kid": "key-1"}, is_private=True
    )
    public_key = private_key.as_dict(is_private=False)
    now = int(time.time())
    provider = {
        "metadata": {
            "issuer": ISSUER,
            "authorization_endpoint": "https://id.example/authorize",
            "token_endpoint": "https://id.example/token",
            "jwks_uri": "https://id.example/jwks",
            "id_token_signing_alg_values_supported": ["RS256"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["client_secret_basic"],
        },
        "claims": {
            "iss": ISSUER,
            "sub": "subject-123",
            "aud": CLIENT_ID,
            "iat": now,
            "exp": now + 300,
            "auth_time": now,
            "nonce": NONCE,
            "email": "person@example.org",
            "email_verified": True,
        },
        "key": private_key,
        "jwks": {"keys": [public_key]},
        "requests": [],
        "status": {},
        "redirect_json": None,
        "raw_responses": {},
        "token_error": None,
        "headers": {"alg": "RS256", "kid": "key-1"},
        "raw_token": None,
    }

    def handle(request):
        provider["requests"].append(request)
        path = request.url.path
        if path in provider["raw_responses"]:
            return httpx.Response(200, content=provider["raw_responses"][path])
        if path in provider["status"]:
            return httpx.Response(
                provider["status"][path],
                headers={"Location": "https://other.example/"},
                json=provider["redirect_json"],
            )
        if path.endswith("/.well-known/openid-configuration"):
            return httpx.Response(200, json=provider["metadata"])
        if path == "/jwks":
            return httpx.Response(200, json=provider["jwks"])
        if path == "/token":
            if provider["token_error"]:
                return httpx.Response(400, json=provider["token_error"])
            id_token = (
                provider["raw_token"]
                or JsonWebToken(["RS256"])
                .encode(provider["headers"], provider["claims"], provider["key"])
                .decode()
            )
            return httpx.Response(
                200,
                json={
                    "access_token": "access-token",
                    "token_type": "Bearer",
                    "id_token": id_token,
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(
        oidc,
        "_http_options",
        lambda: {
            "transport": transport,
            "timeout": httpx.Timeout(10.0),
            "follow_redirects": False,
            "trust_env": False,
        },
    )
    return provider


def client():
    return oidc.OIDCClient(ISSUER, CLIENT_ID, SECRET, REDIRECT)


def test_authorization_and_exchange(provider):
    url = asyncio.run(client().authorization_url("state", NONCE, VERIFIER))
    parsed = urlsplit(url)
    params = parse_qs(parsed.query)
    assert (parsed.scheme, parsed.netloc, parsed.path) == (
        "https",
        "id.example",
        "/authorize",
    )
    assert params["response_type"] == ["code"]
    assert params["scope"] == ["openid email profile"]
    assert params["redirect_uri"] == [REDIRECT]
    assert params["state"] == ["state"]
    assert params["nonce"] == [NONCE]
    assert "prompt" not in params
    assert params["max_age"] == ["30"]
    assert params["code_challenge_method"] == ["S256"]
    expected = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest())
    assert params["code_challenge"] == [expected.rstrip(b"=").decode()]
    assert SECRET not in url and VERIFIER not in url

    claims = asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))
    assert claims == provider["claims"]
    request = next(req for req in provider["requests"] if req.url.path == "/token")
    form = parse_qs(request.content.decode())
    assert form["grant_type"] == ["authorization_code"]
    assert form["code"] == ["auth-code"]
    assert form["redirect_uri"] == [REDIRECT]
    assert form["code_verifier"] == [VERIFIER]
    assert request.headers["authorization"].startswith("Basic ")
    assert SECRET not in request.content.decode()


def test_cross_origin_https_endpoints_with_queries(provider):
    provider["metadata"].update(
        authorization_endpoint="https://login.example/authorize?tenant=one%20two",
        token_endpoint="https://token.example/token?tenant=one%20two",
        jwks_uri="https://keys.example/jwks?keyset=primary",
    )
    instance = client()
    url = asyncio.run(instance.authorization_url("state", NONCE, VERIFIER))
    parsed = urlsplit(url)
    assert parsed.netloc == "login.example"
    parameters = parse_qs(parsed.query)
    assert parameters["tenant"] == ["one two"]
    assert parameters["state"] == ["state"]
    assert parameters["code_challenge_method"] == ["S256"]
    assert (
        asyncio.run(instance.exchange("auth-code", NONCE, VERIFIER))
        == provider["claims"]
    )
    token_request = next(r for r in provider["requests"] if r.url.path == "/token")
    jwks_request = next(r for r in provider["requests"] if r.url.path == "/jwks")
    assert token_request.url.host == "token.example"
    assert token_request.url.params["tenant"] == "one two"
    assert jwks_request.url.host == "keys.example"
    assert jwks_request.url.params["keyset"] == "primary"


def test_cross_origin_endpoints_require_exact_discovery_issuer(provider):
    provider["metadata"]["issuer"] = ISSUER + "/other"
    provider["metadata"]["token_endpoint"] = "https://token.example/token"
    provider["metadata"]["jwks_uri"] = "https://keys.example/jwks"
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))
    assert len(provider["requests"]) == 1


def test_cross_origin_jwks_still_requires_valid_signature(provider):
    provider["metadata"]["jwks_uri"] = "https://keys.example/jwks"
    provider["key"] = JsonWebKey.generate_key(
        "RSA", 2048, {"kid": "key-1"}, is_private=True
    )
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


@pytest.mark.parametrize("path", ["/token", "/jwks"])
def test_cross_origin_endpoint_redirects_are_not_followed(provider, path):
    provider["metadata"]["token_endpoint"] = "https://token.example/token"
    provider["metadata"]["jwks_uri"] = "https://keys.example/jwks"
    provider["status"][path] = 302
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))
    assert all(r.url.host != "other.example" for r in provider["requests"])


def test_token_redirect_with_json_body_is_rejected(provider):
    provider["status"]["/token"] = 302
    provider["redirect_json"] = {"access_token": "token", "id_token": "token"}
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))
    assert all(r.url.path != "/jwks" for r in provider["requests"])


@pytest.mark.parametrize(
    ("endpoint", "query"),
    [
        ("authorization_endpoint", "state=attacker"),
        ("authorization_endpoint", "%63lient_id=attacker"),
        ("authorization_endpoint", "prompt=none"),
        ("authorization_endpoint", "max_age=3600"),
        ("token_endpoint", "code=attacker"),
        ("token_endpoint", "client_secret=attacker"),
    ],
)
def test_endpoint_query_cannot_duplicate_flow_parameters(provider, endpoint, query):
    provider["metadata"][endpoint] += f"?{query}"
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))
    assert len(provider["requests"]) == 1


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("iss", "https://evil.example"),
        ("aud", "different-client"),
        ("aud", ["wellspent", "other"]),
        ("azp", "different-client"),
        ("nonce", "wrong"),
        # Without an id, the time is in the test name and parallel workers disagree on it.
        pytest.param("iat", int(time.time()) + 600, id="iat-future"),
        ("iat", True),
        pytest.param("exp", int(time.time()) - 1, id="exp-past"),
        ("exp", True),
        ("sub", ""),
    ],
)
def test_invalid_claims_rejected(provider, name, value):
    provider["claims"][name] = value
    with pytest.raises(oidc.OIDCError, match="OIDC token exchange failed"):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


@pytest.mark.parametrize(
    "name", ["iss", "aud", "iat", "exp", "sub", "nonce", "auth_time"]
)
def test_missing_required_claims_rejected(provider, name):
    del provider["claims"][name]
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


@pytest.mark.parametrize("auth_time", [None, "123", True, -1, float("nan")])
def test_invalid_authentication_time_rejected(provider, auth_time):
    provider["claims"]["auth_time"] = auth_time
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


@pytest.mark.parametrize(
    ("offset", "accepted"),
    [(-31, False), (-30, True), (0, True), (30, True), (31, False)],
)
def test_authentication_time_freshness_and_clock_skew(
    provider, monkeypatch, offset, accepted
):
    now = 1_800_000_000
    monkeypatch.setattr(oidc.time, "time", lambda: now)
    provider["claims"].update(iat=now, exp=now + 300, auth_time=now + offset)
    if accepted:
        claims = asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))
        assert claims["auth_time"] == now + offset
    else:
        with pytest.raises(oidc.OIDCError):
            asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


@pytest.mark.parametrize(("skew", "accepted"), [(1, True), (30, True), (31, False)])
def test_provider_clock_ahead_is_tolerated_for_every_timestamp(
    provider, monkeypatch, skew, accepted
):
    now = 1_800_000_000
    monkeypatch.setattr(time, "time", lambda: now)
    provider["claims"].update(
        iat=now + skew, exp=now + skew + 300, auth_time=now + min(skew, 30)
    )
    if accepted:
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))
    else:
        with pytest.raises(oidc.OIDCError):
            asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


def test_clock_skew_does_not_extend_token_expiry(provider, monkeypatch):
    now = 1_800_000_000
    monkeypatch.setattr(time, "time", lambda: now)
    provider["claims"].update(iat=now - 300, exp=now - 1, auth_time=now)
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


def test_rejects_bad_signature(provider):
    provider["key"] = JsonWebKey.generate_key(
        "RSA", 2048, {"kid": "key-1"}, is_private=True
    )
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


def test_provider_errors_do_not_expose_sensitive_values(provider):
    provider["token_error"] = {
        "error": "invalid_grant",
        "error_description": f"{SECRET} sensitive-code",
    }
    with pytest.raises(oidc.OIDCError) as error:
        asyncio.run(client().exchange("sensitive-code", NONCE, VERIFIER))
    assert str(error.value) == "OIDC token exchange failed"
    assert error.value.__suppress_context__


@pytest.mark.parametrize(
    "path", ["/tenant/.well-known/openid-configuration", "/token", "/jwks"]
)
def test_malformed_provider_json_is_sanitized(provider, path):
    provider["raw_responses"][path] = SECRET.encode()
    with pytest.raises(oidc.OIDCError, match="OIDC token exchange failed") as error:
        asyncio.run(client().exchange("sensitive-code", NONCE, VERIFIER))
    assert error.value.__suppress_context__


@pytest.mark.parametrize("jwks", [{"keys": ["bad key"]}, {"keys": [{"kty": "RSA"}]}])
def test_malformed_jwks_is_sanitized(provider, jwks):
    provider["jwks"] = jwks
    with pytest.raises(oidc.OIDCError, match="OIDC token exchange failed"):
        asyncio.run(client().exchange("sensitive-code", NONCE, VERIFIER))


@pytest.mark.parametrize("method", ["authorization_url", "exchange"])
@pytest.mark.parametrize("error_type", [RuntimeError, ValueError, TypeError])
def test_unexpected_programming_errors_are_not_masked(monkeypatch, method, error_type):
    async def broken_discovery(self):
        raise error_type("programming error")

    monkeypatch.setattr(oidc.OIDCClient, "_discovery", broken_discovery)
    instance = client()
    operation = (
        instance.authorization_url("state", NONCE, VERIFIER)
        if method == "authorization_url"
        else instance.exchange("auth-code", NONCE, VERIFIER)
    )
    with pytest.raises(error_type, match="programming error"):
        asyncio.run(operation)


def test_unexpected_errors_in_jose_are_not_masked(provider, monkeypatch):
    def broken_decode(*args, **kwargs):
        raise RuntimeError("programming error")

    monkeypatch.setattr(oidc.JsonWebToken, "decode", broken_decode)
    with pytest.raises(RuntimeError, match="programming error"):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


@pytest.mark.parametrize("method", ["authorization_url", "exchange"])
def test_http_errors_are_sanitized(monkeypatch, method):
    async def failing_discovery(self):
        raise httpx.ConnectError(f"transport included {SECRET}")

    monkeypatch.setattr(oidc.OIDCClient, "_discovery", failing_discovery)
    instance = client()
    operation = (
        instance.authorization_url("state", NONCE, VERIFIER)
        if method == "authorization_url"
        else instance.exchange("auth-code", NONCE, VERIFIER)
    )
    with pytest.raises(oidc.OIDCError) as error:
        asyncio.run(operation)
    assert SECRET not in str(error.value)
    assert error.value.__suppress_context__


def test_rejects_symmetric_algorithm_even_if_discovery_advertises_it(provider):
    provider["metadata"]["id_token_signing_alg_values_supported"].append("HS256")
    provider["raw_token"] = (
        JsonWebToken(["HS256"])
        .encode({"alg": "HS256"}, provider["claims"], SECRET)
        .decode()
    )
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


def test_rejects_additional_audiences_even_with_correct_azp(provider):
    provider["claims"]["aud"] = [CLIENT_ID, "another-client"]
    provider["claims"]["azp"] = CLIENT_ID
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("issuer", ISSUER + "/"),
        ("authorization_endpoint", "http://id.example/authorize"),
        ("authorization_endpoint", "https://user@login.example/authorize"),
        ("authorization_endpoint", "https://login.example/authorize#fragment"),
        ("token_endpoint", "http://token.example/token"),
        ("token_endpoint", "https://user@token.example/token"),
        ("token_endpoint", "https://token.example/token#fragment"),
        ("jwks_uri", "http://keys.example/jwks"),
        ("jwks_uri", "https://id.example@evil.example/jwks"),
        ("jwks_uri", "https://keys.example/jwks#fragment"),
        ("jwks_uri", "https://id.example:0/jwks"),
        ("id_token_signing_alg_values_supported", ["HS256", "none"]),
        ("code_challenge_methods_supported", ["plain"]),
        ("token_endpoint_auth_methods_supported", ["none"]),
    ],
)
def test_invalid_discovery_rejected_before_token_request(provider, name, value):
    provider["metadata"][name] = value
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))
    assert [r.url.path for r in provider["requests"]] == [
        "/tenant/.well-known/openid-configuration"
    ]


@pytest.mark.parametrize(
    "path", ["/tenant/.well-known/openid-configuration", "/token", "/jwks"]
)
def test_redirects_rejected_and_secrets_not_leaked(provider, path):
    provider["status"][path] = 302
    with pytest.raises(oidc.OIDCError) as error:
        asyncio.run(client().exchange("sensitive-code", NONCE, VERIFIER))
    assert SECRET not in str(error.value)
    assert "sensitive-code" not in str(error.value)
    assert all(r.url.host == "id.example" for r in provider["requests"])


def test_post_client_authentication(provider):
    provider["metadata"]["token_endpoint_auth_methods_supported"] = [
        "client_secret_post"
    ]
    asyncio.run(client().exchange("auth-code", NONCE, VERIFIER))
    request = next(req for req in provider["requests"] if req.url.path == "/token")
    assert parse_qs(request.content.decode())["client_secret"] == [SECRET]
    assert "authorization" not in request.headers


@pytest.mark.parametrize(
    "issuer",
    [
        "http://id.example",
        "https://user@id.example",
        "https://id.example?query=1",
        "https://id.example#fragment",
        "https://id.example:bad",
    ],
)
def test_invalid_issuer(issuer):
    with pytest.raises(ValueError):
        oidc.OIDCClient(issuer, CLIENT_ID, SECRET, REDIRECT)


@pytest.mark.parametrize("verifier", ["", "a" * 42, "a" * 129, "!" * 50])
def test_invalid_verifier_rejected_before_network(provider, verifier):
    with pytest.raises(oidc.OIDCError):
        asyncio.run(client().authorization_url("state", NONCE, verifier))
    assert not provider["requests"]
