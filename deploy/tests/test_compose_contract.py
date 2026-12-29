import re
from ipaddress import ip_address, ip_network
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

ROOT = Path(__file__).resolve().parents[2]


def load_compose(name: str = "docker-compose.yml") -> dict[str, Any]:
    return dict(yaml.safe_load((ROOT / "deploy" / name).read_text()))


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


def test_services_come_back_after_a_restart_but_migrations_run_once() -> None:
    services = load_compose()["services"]
    assert {name: service.get("restart") for name, service in services.items()} == {
        "db": "unless-stopped",
        "migrate": "no",
        "api": "unless-stopped",
        "web": "unless-stopped",
    }
    trial = load_compose("docker-compose.local-https.yml")["services"]
    assert trial["local-https"].get("restart") == "unless-stopped"


def test_frontend_range_is_fixed_and_can_be_changed() -> None:
    name, default = network_range("frontend")
    assert name == "FRONTEND_SUBNET"
    assert example_settings()[name] == default

    gateway_name, gateway_default = network_range("gateway")
    assert gateway_name != name
    assert not ip_network(default).overlaps(ip_network(gateway_default))


def test_only_loopback_is_trusted_by_default() -> None:
    web = load_compose()["services"]["web"]["environment"]
    assert variable(web["FORWARDED_ALLOW_IPS"]) == (
        "FORWARDED_ALLOW_IPS",
        "127.0.0.1,::1",
    )
    assert example_settings()["FORWARDED_ALLOW_IPS"] == "127.0.0.1,::1"


def test_documented_proxy_addresses_match_the_frontend_range() -> None:
    subnet = ip_network(network_range("frontend")[1])
    gateway = str(next(subnet.hosts()))
    known = {str(subnet), gateway, network_range("gateway")[1]}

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
