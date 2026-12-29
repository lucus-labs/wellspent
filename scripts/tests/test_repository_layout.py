import re
import shutil
import sqlite3
import subprocess
import tomllib
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import psycopg
import pytest
import yaml  # type: ignore[import-untyped]
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.main import create_app
from fastapi.testclient import TestClient

from factory.gate import design_numbers

ROOT = Path(__file__).resolve().parents[2]


def normalized(name: str) -> str:
    # These all name one package: wellspent-taxdata, wellspent_taxdata, Wellspent.Taxdata.
    return re.sub(r"[-_.]+", "-", name).lower()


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


def test_lock_can_be_regenerated_and_installed_without_local_packages() -> None:
    projects = {
        path.parent: tomllib.loads(path.read_text())
        for path in (ROOT / "src").glob("*/pyproject.toml")
    }
    folders = {
        normalized(config["project"]["name"]): path for path, config in projects.items()
    }
    lock = (ROOT / "requirements.lock").read_text().splitlines()
    command_line = next(line for line in lock if "uv pip compile" in line)
    left_out = {
        normalized(name)
        for name in re.findall(r"--no-emit-package (\S+)", command_line)
    }

    # Without a source, uv looks for a local package on PyPI and can't write the lock.
    for folder, config in projects.items():
        uv = config.get("tool", {}).get("uv", {})
        sources = {normalized(key): src for key, src in uv.get("sources", {}).items()}
        for dependency in config["project"].get("dependencies", []):
            name = normalized(re.split(r"[^A-Za-z0-9._-]", dependency)[0])
            if name in folders:
                source = sources.get(name, {}).get("path")
                assert source, f"{folder.name} needs a uv source for {name}"
                assert (folder / source).resolve() == folders[name]
                # Without this, regenerating the lock would add the local package.
                assert name in left_out, f"lock needs --no-emit-package {name}"

    # The API image has only the lock, so a path or local package in it can't install.
    for line in lock:
        if line and not line.lstrip().startswith("#"):
            pinned = re.match(r"([A-Za-z0-9._-]+)(\[[^]]+\])?==", line)
            assert pinned and normalized(pinned.group(1)) not in folders, line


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


def form_fields(name: str) -> dict[str, Any]:
    form = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE" / name).read_text())
    return {item["attributes"].get("label"): item for item in form["body"]}


def test_each_kind_of_issue_has_one_form() -> None:
    folder = ROOT / ".github/ISSUE_TEMPLATE"
    assert {path.stem for path in folder.iterdir()} == {
        "config",
        "epic",
        "feature",
        "design",
        "story",
        "fix",
        "bug_report",
        "docs_update",
        "security_concern",
    }


def test_issue_forms_have_the_folders_field_the_factory_reads() -> None:
    for name in ("design.yml", "story.yml", "fix.yml"):
        assert form_fields(name)["Folders"]["validations"]["required"], name
    # A feature says what, never how.
    assert "Folders" not in form_fields("feature.yml")


def test_pull_request_template_asks_the_same_ux_question_as_the_forms() -> None:
    template = (ROOT / ".github/pull_request_template.md").read_text()
    choices = re.findall(r"^- \[ \] (.+)$", template, re.MULTILINE)
    for name in ("design.yml", "story.yml", "fix.yml"):
        options = form_fields(name)["UX review"]["attributes"]["options"]
        assert options == choices, name


def test_pull_request_template_links_a_design_only_when_someone_adds_one() -> None:
    template = (ROOT / ".github/pull_request_template.md").read_text()
    assert "Design:" in template and "Closes" in template
    assert "## What you can try" in template
    # The picker looks for issue numbers even in hidden comments.
    assert not re.search(r"#\d", template)
    assert design_numbers(template) == set()
    filled_in = template.replace("## What you", "Design: #13\n\n## What you")
    assert design_numbers(filled_in) == {13}


@pytest.mark.parametrize(
    ("version", "warnings"), [("v24.3.0", 2), ("v26.1.0", 0), ("v2.6.0", 2)]
)
def test_build_warns_about_the_wrong_node_version(
    tmp_path: Path, version: str, warnings: int
) -> None:
    # Every tool is a stand-in, so only the script itself runs.
    tools = tmp_path / "bin"
    for folder in (tools, tmp_path / ".venv/bin", tmp_path / "src/web"):
        folder.mkdir(parents=True)
    for tool in ("bin/npm", "bin/docker", "bin/node") + tuple(
        f".venv/bin/{name}" for name in ("python", "ruff", "mypy")
    ):
        (tmp_path / tool).write_text(f"#!/bin/sh\necho {version}\n")
        (tmp_path / tool).chmod(0o755)
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts/build.sh", tmp_path / "scripts")
    (tmp_path / ".nvmrc").write_text("26\n")

    result = subprocess.run(
        [str(tmp_path / "scripts/build.sh")],
        check=False,
        capture_output=True,
        text=True,
        env={"PATH": f"{tools}:/usr/bin:/bin"},
    )

    assert result.returncode == 0, result.stderr
    assert "Build complete." in result.stdout
    assert result.stderr.count("Warning: this repository uses Node 26") == warnings
