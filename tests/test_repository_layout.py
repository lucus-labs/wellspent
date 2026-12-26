from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_required_repository_directories_exist() -> None:
    for name in ("web", "api", "engine", "taxdata", "tests", "deploy"):
        assert (ROOT / name).is_dir(), name


def test_runtime_versions_are_pinned() -> None:
    assert (ROOT / ".python-version").read_text().strip() == "3.14"
    assert (ROOT / ".nvmrc").read_text().strip() == "26"
    assert (ROOT / "requirements.in").is_file()
    assert (ROOT / "requirements.lock").is_file()
    lock = (ROOT / "requirements.lock").read_text()
    assert "fastapi==" in lock
    assert "psycopg==" in lock


def test_tax_parameter_years_exist() -> None:
    for year in ("2026", "2027"):
        year_dir = ROOT / "taxdata" / year
        assert (year_dir / "federal.json").is_file()
        assert (year_dir / "alberta.json").is_file()


def test_compose_stack_has_required_services() -> None:
    compose = (ROOT / "deploy" / "docker-compose.yml").read_text()
    for service in ("db:", "migrate:", "api:", "web:", "postgres-data:"):
        assert service in compose


def test_api_has_liveness_and_readiness_endpoints() -> None:
    main = (ROOT / "api" / "app" / "main.py").read_text()
    assert '@app.get("/api/health")' in main
    assert '@app.get("/api/ready")' in main
    assert "cursor.execute(" in main


def test_api_readiness_is_used_by_compose() -> None:
    compose = (ROOT / "deploy" / "docker-compose.yml").read_text()
    assert "/ready" in compose


def test_configuration_example_and_secret_ignore_rules_exist() -> None:
    example = (ROOT / ".env.example").read_text()
    for name in (
        "PUBLIC_BASE_URL",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "APP_BIND_ADDRESS",
        "APP_PORT",
    ):
        assert f"{name}=" in example

    gitignore = (ROOT / ".gitignore").read_text()
    assert "*.secret" in gitignore
    assert "deploy/secrets/" in gitignore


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


def test_alembic_migrations_are_configured() -> None:
    api_config = (ROOT / "api" / "pyproject.toml").read_text()
    alembic_config = (ROOT / "api" / "alembic.ini").read_text()
    env = (ROOT / "api" / "alembic" / "env.py").read_text()
    revision = (ROOT / "api" / "alembic" / "versions" / "001_initial.py").read_text()
    compose = (ROOT / "deploy" / "docker-compose.yml").read_text()

    assert "alembic" in api_config
    assert "script_location" in alembic_config
    assert "DATABASE_URL_FILE" in env
    assert 'revision = "001_initial"' in revision
    assert "down_revision = None" in revision
    assert "op.create_table" in revision
    assert "op.drop_table" in revision
    assert 'command: ["upgrade", "head"]' in compose


def test_engine_has_no_web_or_database_imports() -> None:
    import ast
    import subprocess
    import sys

    forbidden = {
        "fastapi",
        "sqlalchemy",
        "psycopg",
        "psycopg2",
        "alembic",
        "django",
        "flask",
        "starlette",
        "sqlite3",
        "asyncpg",
    }

    for path in (ROOT / "engine").rglob("*.py"):
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue

            assert not any(name.split(".", 1)[0] in forbidden for name in names), path

    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/check_engine_boundary.py")],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
