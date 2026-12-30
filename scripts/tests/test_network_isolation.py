"""The isolation check must fail for a leak, and for a probe that never ran."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_network_isolation.sh"

# The database is on one network. The app is on two, so it has two addresses.
DOCKER = """#!/bin/sh
here=$(dirname "$0")
case "$*" in
  run*)
    export NETWORK="${4#wellspent_}"
    if grep -qx "$NETWORK ${10} ${11}" "$here/broken"; then
      touch "$here/started/$$"
      exit 125
    fi
    shift 7
    exec bash "$@"
    ;;
  compose*) for service; do :; done; echo "$service" ;;
  port*) cat "$here/ports-$2" ;;
  *compose.project*) echo wellspent ;;
  *range*db) echo "10.0.1.2 " ;;
  *range*app) echo "10.0.1.3 10.0.2.3 " ;;
  *wellspent_data*) echo 10.0.1.2 ;;
  *wellspent_frontend*) echo 10.0.2.3 ;;
  *) exit 1 ;;
esac
"""
# Stands in for the connection. It answers only once all five probes have started, so
# running them one by one never finishes.
TIMEOUT = """#!/bin/bash
here=$(dirname "$0")
IFS=/ read -r _ _ _ ip port <<< "$4"
echo "$NETWORK $ip $port" > "$here/started/$$"
echo "$1" >> "$here/seconds"
for _ in {1..200}; do
  if [ "$(ls "$here/started" | wc -l)" -eq 5 ]; then
    grep -qx "$NETWORK $ip $port" "$here/reachable" && exit 0
    exit "$(cat "$here/blocked-code")"
  fi
  sleep 0.05
done
exit 99
"""
SERVICES = ["db", "app"]
APP_PORT = "80/tcp -> 127.0.0.1:8000\n"
CONTROLS = {
    "data 10.0.1.2 5432": "Postgres on data",
    "frontend 10.0.2.3 80": "app on frontend",
}
ISOLATED = {
    "frontend 10.0.1.2 5432": "Postgres",
    "frontend 10.0.1.3 8000": "API",
    "frontend 10.0.2.3 8000": "API",
}


class Stack:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        (folder / "started").mkdir()
        for name, text in {"docker": DOCKER, "timeout": TIMEOUT}.items():
            self.answers(**{name: text})
            (folder / name).chmod(0o755)
        self.answers(**{"ports-db": "", "ports-app": APP_PORT})
        self.answers(broken="", reachable="\n".join(CONTROLS))
        self.answers(**{"blocked-code": "124"})

    def answers(self, **files: str) -> None:
        for name, text in files.items():
            (self.folder / name).write_text(text, encoding="utf-8")

    def check(self) -> subprocess.CompletedProcess[str]:
        path = f"{self.folder}{os.pathsep}{os.environ['PATH']}"
        return subprocess.run(
            [str(SCRIPT), "-f", "deploy/docker-compose.yml"],
            env={"PATH": path},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def problems(self) -> list[str]:
        result = self.check()
        assert result.returncode == 1, result.stdout + result.stderr
        assert "passed" not in result.stdout
        return result.stderr.splitlines()


@pytest.fixture
def stack(tmp_path: Path) -> Stack:
    return Stack(tmp_path)


@pytest.mark.parametrize("blocked", ["1", "124"], ids=["refused", "timed out"])
def test_an_isolated_stack_passes_with_every_probe(stack: Stack, blocked: str) -> None:
    stack.answers(**{"blocked-code": blocked})

    result = stack.check()

    assert result.returncode == 0, result.stderr
    assert result.stdout == "Network isolation check passed.\n"
    started = [
        file.read_text(encoding="utf-8").strip()
        for file in (stack.folder / "started").iterdir()
    ]
    assert sorted(started) == sorted([*CONTROLS, *ISOLATED])
    seconds = (stack.folder / "seconds").read_text(encoding="utf-8").split()
    assert seconds == ["4"] * 5


@pytest.mark.parametrize("probe", ISOLATED)
def test_each_leak_fails(stack: Stack, probe: str) -> None:
    stack.answers(reachable="\n".join([*CONTROLS, probe]))
    network = probe.split()[0]
    assert stack.problems() == [f"FAIL: {ISOLATED[probe]} is reachable from {network}"]


@pytest.mark.parametrize("control", CONTROLS)
def test_each_control_must_connect(stack: Stack, control: str) -> None:
    stack.answers(reachable="\n".join(set(CONTROLS) - {control}))
    assert stack.problems() == [
        f"FAIL: control probe could not reach {CONTROLS[control]}"
    ]


@pytest.mark.parametrize("probe", [*CONTROLS, *ISOLATED])
def test_a_probe_that_never_started_is_not_isolation(stack: Stack, probe: str) -> None:
    stack.answers(broken=probe)
    [problem] = stack.problems()
    assert problem.startswith("FAIL: the probe of")
    assert problem.endswith(f"from {probe.split()[0]} could not run")


@pytest.mark.parametrize("code", ["2", "125", "127", "137"])
def test_a_probe_that_broke_is_not_isolation(stack: Stack, code: str) -> None:
    stack.answers(**{"blocked-code": code})
    problems = stack.problems()
    assert len(problems) == len(ISOLATED)
    assert all(problem.endswith("could not run") for problem in problems)


def test_every_problem_is_listed(stack: Stack) -> None:
    [first, second, *_] = ISOLATED
    stack.answers(reachable="\n".join([*CONTROLS, first]), broken=second)
    assert len(stack.problems()) == 2


def test_a_published_database_port_fails(stack: Stack) -> None:
    stack.answers(**{"ports-db": "5432/tcp -> 127.0.0.1:5432\n"})
    assert stack.problems() == ["FAIL: db publishes a host port"]


@pytest.mark.parametrize("port", ["8000/tcp", "80/udp", "8080/tcp"])
@pytest.mark.parametrize("first", [True, False])
def test_the_app_may_publish_only_port_80(stack: Stack, port: str, first: bool) -> None:
    ports = [f"{port} -> 127.0.0.1:8001\n", APP_PORT]
    stack.answers(**{"ports-app": "".join(ports if first else reversed(ports))})
    assert stack.problems() == ["FAIL: app publishes a port other than 80"]


def test_the_app_must_publish_port_80(stack: Stack) -> None:
    stack.answers(**{"ports-app": ""})
    assert stack.problems() == ["FAIL: app doesn't publish port 80"]


@pytest.mark.parametrize("service", SERVICES)
def test_ports_that_cannot_be_read_fail(stack: Stack, service: str) -> None:
    (stack.folder / f"ports-{service}").unlink()
    assert len(stack.problems()) == 1
