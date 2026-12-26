from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_required_repository_directories_exist() -> None:
    for name in ("web", "api", "engine", "taxdata", "tests", "deploy"):
        assert (ROOT / name).is_dir(), name


def test_runtime_versions_are_pinned() -> None:
    assert (ROOT / ".python-version").read_text().strip() == "3.14"
    assert (ROOT / ".nvmrc").read_text().strip() == "26"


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
