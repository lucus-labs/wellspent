import re
import sqlite3
import tomllib
from pathlib import Path
from unittest.mock import MagicMock

import psycopg
import pytest
import yaml  # type: ignore[import-untyped]
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.main import create_app
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]


def project_dependencies(package: str) -> set[str]:
    config = tomllib.loads((ROOT / "src" / package / "pyproject.toml").read_text())
    names = (
        re.match(r"[A-Za-z0-9._-]+", dependency)
        for dependency in config["project"]["dependencies"]
    )
    return {name.group().lower() for name in names if name}


def alembic_config() -> Config:
    return Config(ROOT / "src" / "api" / "alembic.ini")


def test_required_repository_directories_exist() -> None:
    for name in (
        "src/web",
        "src/web/src/modules",
        "src/web/src/features",
        "src/api",
        "src/api/app/modules",
        "src/api/app/features",
        "src/engine",
        "src/taxdata",
        "tests",
        "deploy",
        "factory",
    ):
        assert (ROOT / name).is_dir(), name


def test_engine_package_is_flat() -> None:
    assert (ROOT / "src" / "engine" / "__init__.py").is_file()
    assert not (ROOT / "src" / "engine" / "src" / "engine" / "__init__.py").exists()


def test_runtime_versions_are_pinned() -> None:
    assert (ROOT / ".python-version").read_text().strip() == "3.14"
    assert (ROOT / ".nvmrc").read_text().strip() == "26"
    assert (ROOT / "requirements.in").is_file()
    assert (ROOT / "requirements.lock").is_file()
    lock = (ROOT / "requirements.lock").read_text()
    assert "fastapi==" in lock
    assert "psycopg==" in lock


def test_tax_parameter_years_exist() -> None:
    taxdata = ROOT / "src" / "taxdata"
    config = tomllib.loads((taxdata / "pyproject.toml").read_text())
    packaged = {
        path
        for pattern in config["tool"]["setuptools"]["package-data"]["taxdata"]
        for path in taxdata.glob(pattern)
    }
    for year in ("2026", "2027"):
        for name in ("federal.json", "alberta.json"):
            assert taxdata / year / name in packaged

    assert "wellspent-taxdata" in project_dependencies("engine")


def test_api_has_liveness_and_readiness_endpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connect = MagicMock()
    monkeypatch.delenv("DATABASE_URL_FILE", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://app@db.invalid/app")
    monkeypatch.setattr(psycopg, "connect", connect)
    client = TestClient(create_app("http://localhost:8000"))

    assert client.get("/api/health").status_code == 200
    connect.assert_not_called()
    assert client.get("/api/ready").status_code == 200
    calls = [name for name, _, _ in connect.mock_calls]
    assert any(name.endswith(".execute") for name in calls), "readiness runs no query"

    connect.side_effect = psycopg.OperationalError("database is down")
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/ready").status_code == 503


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


def test_published_migrations_keep_one_linear_history() -> None:
    scripts = ScriptDirectory.from_config(alembic_config())
    history = [revision.revision for revision in scripts.walk_revisions()][::-1]

    # Existing databases record these IDs, so they can be added to but not changed.
    assert history[:4] == [
        "001_initial",
        "002_security_model",
        "003_session_authentication_time",
        "004_link_requester",
    ]
    assert scripts.get_bases() == ["001_initial"]
    assert len(scripts.get_heads()) == 1


def test_initial_migration_runs_both_ways_using_the_url_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    database = tmp_path / "test.db"
    url_file = tmp_path / "database-url"
    url_file.write_text(f"sqlite:///{database}\n")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL_FILE", str(url_file))

    def tables() -> set[str]:
        connection = sqlite3.connect(database)
        try:
            rows = connection.execute("SELECT name FROM sqlite_master")
            return {name for (name,) in rows}
        finally:
            connection.close()

    command.upgrade(alembic_config(), "001_initial")
    assert "schema_migrations" in tables()
    command.downgrade(alembic_config(), "base")
    assert "schema_migrations" not in tables()


def test_deployment_migrates_to_the_latest_revision() -> None:
    compose = yaml.safe_load((ROOT / "deploy" / "docker-compose.yml").read_text())

    assert "alembic" in project_dependencies("api")
    assert compose["services"]["migrate"]["command"] == ["upgrade", "head"]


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

    for path in (ROOT / "src" / "engine").rglob("*.py"):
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


def test_issue_forms_have_the_folders_field_the_factory_reads() -> None:
    for name in ("feature_or_task.yml", "tier2_plan.yml"):
        form = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE" / name).read_text())
        fields = {item["attributes"].get("label"): item for item in form["body"]}
        assert fields["Folders"]["validations"]["required"], name
