"""Reuse the sign-in tests' client and identity provider, and set the API's clock."""

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.features.household_profile import details
from app.modules.auth.tests.test_auth import auth_env, identity_provider, signin

__all__ = ["auth_env", "identity_provider"]


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Set the API's clock. It starts at noon in Alberta on July 1, 2027."""

    def set_clock(utc: datetime) -> None:
        monkeypatch.setattr(details, "now", lambda: utc)

    set_clock(datetime(2027, 7, 1, 18, 0, tzinfo=UTC))
    return set_clock


@pytest.fixture
def admin(auth_env: Any) -> TestClient:
    client: TestClient = auth_env[0]
    signin(client)
    return client


@pytest.fixture
def database_url_in_use(auth_env: Any) -> str:
    url: str = auth_env[1]
    return url
