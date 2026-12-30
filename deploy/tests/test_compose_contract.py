import re
from ipaddress import ip_address, ip_network
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import yaml  # type: ignore[import-untyped]

ROOT = Path(__file__).resolve().parents[2]


def load_compose(name: str = "docker-compose.yml") -> dict[str, Any]:
    return dict(yaml.safe_load((ROOT / "deploy" / name).read_text()))


def released_version() -> str:
    """The version that the published Compose file runs by default."""
    image = load_compose("docker-compose.release.yml")["services"]["app"]["image"]
    default = re.fullmatch(
        r"ghcr\.io/lucus-labs/wellspent:\$\{WELLSPENT_VERSION:-(\d+\.\d+\.\d+)\}", image
    )
    assert default, f"{image} isn't a published release"
    return default[1]


def variable(value: str) -> tuple[str, str]:
    """Split "${NAME:-default}" into its name and default."""
    match = re.fullmatch(r"\$\{(\w+):-(.*)\}", value)
    assert match, f"{value} can't be changed with a setting"
    return match[1], match[2]


def network_range(name: str) -> tuple[str, str]:
    (config,) = load_compose()["networks"][name]["ipam"]["config"]
    return variable(config["subnet"])


def example_settings() -> dict[str, str]:
    lines = (ROOT / ".env.example").read_text().splitlines()
    return dict(
        line.split("=", 1) for line in lines if "=" in line and not line.startswith("#")
    )


def test_the_stack_has_one_app_and_one_database() -> None:
    """F3. The local HTTPS proxy is a separate file, and adds only itself."""
    compose = load_compose()
    assert set(compose["services"]) == {"app", "db"}
    assert set(compose["volumes"]) == {"postgres-data"}
    added = {
        "docker-compose.release.yml": set(),
        "docker-compose.local-https.yml": {"local-https"},
        "docker-compose.secrets.example.yml": set(),
        "docker-compose.oidc-bootstrap.example.yml": set(),
    }
    assert {path.name for path in (ROOT / "deploy").glob("docker-compose.*.yml")} == {
        *added
    }
    for name, services in added.items():
        assert set(load_compose(name)["services"]) <= {"app", "db"} | services, name


def test_the_app_is_built_from_the_clone_with_its_own_start_command() -> None:
    """F2. Naming an image would let one copy replace another's."""
    app = load_compose()["services"]["app"]
    assert app["build"] == {"context": ".."}
    assert not {"image", "container_name", "command", "entrypoint"} & set(app)
    assert app["depends_on"] == {"db": {"condition": "service_healthy"}}


def test_a_release_differs_only_in_its_name_and_where_the_image_comes_from() -> None:
    """F1. An installed copy has the name that Compose gives a clone's stack."""
    release, clone = load_compose("docker-compose.release.yml"), load_compose()
    assert release.pop("name") == "deploy"
    assert "name" not in clone
    assert released_version()
    del release["services"]["app"]["image"], clone["services"]["app"]["build"]
    assert release == clone
    # A comment, so the version in the file is the one that runs.
    assert "WELLSPENT_VERSION" not in example_settings()
    assert "# WELLSPENT_VERSION=" in (ROOT / ".env.example").read_text()


def test_only_the_app_is_published_and_only_the_app_reaches_the_database() -> None:
    """N2."""
    compose = load_compose()
    services = compose["services"]
    assert "ports" not in services["db"]
    assert services["app"]["ports"] == [
        "${APP_BIND_ADDRESS:-127.0.0.1}:${APP_PORT:-8000}:80"
    ]
    assert services["db"]["networks"] == ["data"]
    assert set(compose["networks"]) == {"data", "frontend"}
    assert compose["networks"]["data"] == {"internal": True}
    # A proxy container from before this name changed may still point at "web".
    assert services["app"]["networks"] == {
        "data": None,
        "frontend": {"aliases": ["web"]},
    }


@pytest.mark.parametrize("path", ["", "/", "/money", "/money/"])
@pytest.mark.parametrize("status", [200, 503])
def test_the_health_check_asks_for_ready_under_the_public_path(
    path: str, status: int
) -> None:
    """N6."""
    health = load_compose()["services"]["app"]["healthcheck"]
    command, python, option, code = health["test"]
    assert (command, python, option) == ("CMD", "python", "-c")
    # Long enough for a database update.
    assert health["start_period"] == "300s"
    address = {"PUBLIC_BASE_URL": f"https://money.example.com{path}"}
    connection = MagicMock()
    connection.return_value.getresponse.return_value.status = status

    with (
        patch.dict("os.environ", address),
        patch("http.client.HTTPConnection", connection),
        pytest.raises(SystemExit) as stopped,
    ):
        exec(code, {})  # noqa: S102

    assert bool(stopped.value.code) == (status != 200)
    connection.assert_called_once_with("127.0.0.1", timeout=3)
    connection.return_value.request.assert_called_once_with(
        "GET", path.rstrip("/") + "/ready"
    )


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


def test_services_come_back_after_a_restart() -> None:
    services = load_compose()["services"]
    assert {name: service.get("restart") for name, service in services.items()} == {
        "db": "unless-stopped",
        "app": "unless-stopped",
    }
    trial = load_compose("docker-compose.local-https.yml")["services"]
    assert trial["local-https"].get("restart") == "unless-stopped"


def test_frontend_range_is_fixed_and_can_be_changed() -> None:
    name, default = network_range("frontend")
    assert name == "FRONTEND_SUBNET"
    assert example_settings()[name] == default


def test_only_loopback_is_trusted_by_default() -> None:
    app = load_compose()["services"]["app"]["environment"]
    assert variable(app["FORWARDED_ALLOW_IPS"]) == (
        "FORWARDED_ALLOW_IPS",
        "127.0.0.1,::1",
    )
    assert example_settings()["FORWARDED_ALLOW_IPS"] == "127.0.0.1,::1"


def test_documented_proxy_addresses_match_the_frontend_range() -> None:
    subnet = ip_network(network_range("frontend")[1])
    gateway = str(next(subnet.hosts()))
    known = {str(subnet), gateway}

    def addresses(name: str, before: str = "") -> set[str]:
        text = (ROOT / name).read_text()
        return set(re.findall(before + r"(172\.30\.\d+\.\d+(?:/\d+)?)", text))

    assert addresses(".env.example") == known
    # The guide also shows how to choose another range.
    assert addresses("docs/install.md") == known | {"172.30.60.0/24", "172.30.60.1"}

    fixed = addresses("deploy/README.md") - known
    assert len(fixed) == 1, "the proxy container's address differs between steps"
    assert ip_address(*fixed) in subnet

    # Only the proxy's own address may be trusted, never the whole range.
    trusted = r"FORWARDED_ALLOW_IPS\W+(?:to\W+)?"
    assert addresses("docs/install.md", trusted) == {gateway}
    assert addresses("deploy/README.md", trusted) == fixed


def test_the_guide_names_the_version_that_the_release_file_runs() -> None:
    """F8. A new release changes both, so no step can download or check another one."""
    guide = (ROOT / "docs/install.md").read_text()
    # Not network addresses, which have a fourth number.
    version = r"(?<![\w.])v?\d+\.\d+\.\d+(?:-[\w.]*\w)?(?!\.?\d)"
    downloads = r"raw\.githubusercontent\.com/lucus-labs/wellspent/([^/\s]+)/"
    for named in (version, downloads, r"git diff .* (\S+) -- "):
        assert set(re.findall(named, guide)) == {released_version()}, named
