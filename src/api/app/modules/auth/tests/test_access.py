import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_unlisted_feature_route_needs_a_session(monkeypatch, method: str) -> None:
    router = APIRouter()
    calls = []

    @router.api_route("/api/new-feature", methods=[method])
    def new_feature() -> None:
        calls.append(method)

    monkeypatch.setattr("app.main.FEATURE_ROUTERS", (router,))
    monkeypatch.setenv("AUTH_MODE", "local")
    monkeypatch.setenv("AUTH_CSRF_SECRET", "test-csrf-secret-with-more-than-32-bytes")
    monkeypatch.setenv("DATABASE_URL", "postgresql://app:private@db.invalid/app")
    client = TestClient(
        create_app("https://example.test/wellspent"), base_url="https://example.test"
    )

    response = client.request(method, "/wellspent/api/new-feature")

    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required"}
    assert calls == []
    assert client.get("/wellspent/api/unknown").status_code == 404
