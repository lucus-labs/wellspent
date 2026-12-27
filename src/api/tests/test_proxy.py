import asyncio
from pathlib import Path
from typing import Any, cast

import pytest
from app.config import config_value, public_base_path
from app.main import create_app
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware


async def request(app, path: str, *, peer: str, headers: list[tuple[bytes, bytes]]):
    messages = []
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": (peer, 12345),
        "server": ("app", 8000),
    }

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    await app(scope, receive, send)
    start = messages[0]
    return (
        start["status"],
        dict(start["headers"]),
        b"".join(message.get("body", b"") for message in messages[1:]),
    )


@pytest.mark.parametrize("prefix", ["", "/wellspent"])
def test_api_works_at_public_prefix_without_serving_frontend(prefix: str) -> None:
    app = create_app(f"https://example.com{prefix}")
    headers = [(b"host", b"example.com")]

    status, _, body = asyncio.run(
        request(app, f"{prefix}/", peer="127.0.0.1", headers=headers)
    )
    assert status == 404
    status, _, body = asyncio.run(
        request(app, f"{prefix}/api/health", peer="127.0.0.1", headers=headers)
    )
    assert (status, body) == (200, b'{"status":"ok"}')


@pytest.mark.parametrize("prefix", ["", "/wellspent"])
@pytest.mark.parametrize(
    ("peer", "scheme"),
    [("192.0.2.10", "https"), ("192.0.2.11", "http")],
)
def test_redirect_only_trusts_configured_proxy(
    prefix: str, peer: str, scheme: str
) -> None:
    app = ProxyHeadersMiddleware(
        cast(Any, create_app(f"https://example.com{prefix}")),
        trusted_hosts="192.0.2.10",
    )
    headers = [
        (b"host", b"example.com"),
        (b"x-forwarded-proto", b"https"),
        (b"x-forwarded-for", b"203.0.113.1"),
        (b"x-forwarded-host", b"attacker.example"),
        (b"x-forwarded-prefix", b"/attacker"),
    ]
    status, response_headers, _ = asyncio.run(
        request(app, f"{prefix}/api/health/", peer=peer, headers=headers)
    )
    assert status == 307
    assert (
        response_headers[b"location"]
        == f"{scheme}://example.com{prefix}/api/health".encode()
    )


@pytest.mark.parametrize(
    "url",
    [
        "example.com",
        "https://user@example.com",
        "https://example.com/a/../b",
        "https://example.com/path?query=1",
        "https://example.com:invalid",
    ],
)
def test_invalid_public_base_url_is_rejected(url: str) -> None:
    with pytest.raises(ValueError, match="PUBLIC_BASE_URL"):
        public_base_path(url)


def test_config_value_prefers_secret_file(tmp_path: Path, monkeypatch) -> None:
    secret = tmp_path / "database.secret"
    secret.write_text("postgresql://secret@db:5432/wellspent\n")
    monkeypatch.setenv("DATABASE_URL", "postgresql://default@db:5432/wellspent")
    monkeypatch.setenv("DATABASE_URL_FILE", str(secret))

    assert config_value("DATABASE_URL") == "postgresql://secret@db:5432/wellspent"


def test_config_value_reads_environment_and_default(monkeypatch) -> None:
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
    monkeypatch.delenv("PUBLIC_BASE_URL_FILE", raising=False)

    assert (
        config_value("PUBLIC_BASE_URL", "http://localhost:8000")
        == "http://localhost:8000"
    )
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.com")
    assert config_value("PUBLIC_BASE_URL") == "https://example.com"
