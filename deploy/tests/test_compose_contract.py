from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_compose_stack_has_required_services() -> None:
    compose = (ROOT / "deploy" / "docker-compose.yml").read_text()
    for service in ("db:", "migrate:", "api:", "web:", "postgres-data:"):
        assert service in compose


def test_api_readiness_is_used_by_compose() -> None:
    compose = (ROOT / "deploy" / "docker-compose.yml").read_text()
    assert "/ready" in compose


def test_compose_supports_config_and_secret_file_settings() -> None:
    compose = (ROOT / "deploy" / "docker-compose.yml").read_text()
    for name in (
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD_FILE",
        "DATABASE_URL_FILE",
        "PUBLIC_BASE_URL",
    ):
        assert name in compose


def test_database_errors_leave_out_the_values_that_failed() -> None:
    compose = (ROOT / "deploy" / "docker-compose.yml").read_text()
    database = compose.split("\n  db:\n")[1].split("\n  migrate:\n")[0]
    settings = [line.strip() for line in database.splitlines()]
    assert 'command: ["postgres", "-c", "log_error_verbosity=terse"]' in settings
