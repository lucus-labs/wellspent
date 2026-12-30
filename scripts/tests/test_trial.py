from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / ".github" / "skills" / "designs-and-stories"
TRIAL = SKILL / "trial.mjs"
SIGN_IN = SKILL / "sign-in.mjs"
LABEL = "label=wellspent.trial=wellspent-try-story-79"
PROJECT = "label=com.docker.compose.project=wellspent-try-story-79"

# Answers with the files beside it, and records each command and the settings it was given.
DOCKER = """#!/bin/sh
here=$(dirname "$0")
echo "$*" >> "$here/calls"
case "$*" in
  *" config "*) cat "$here/plan" ;;
  *" build") exit "$(cat "$here/build")" ;;
  compose*) env > "$here/settings" ;;
  *{{.Ports}}*) cat "$here/ports" ;;
  *{{.ID}}*) cat "$here/running" ;;
  inspect*) cat "$here/settings-of-$2" ;;
  *"$(cat "$here/filter")"*) echo "$1-found" ;;
esac
"""
PLAN: dict[str, dict[str, object]] = {
    "services": {
        "api": {"build": {}},
        "db": {"ports": [{"target": 5432, "host_ip": "127.0.0.1"}]},
    },
    "networks": {"data": {}},
    "volumes": {"postgres-data": {}},
}


class Docker:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        docker = folder / "docker"
        docker.write_text(DOCKER, encoding="utf-8")
        docker.chmod(0o755)
        self.answers(filter="nothing", plan=json.dumps(PLAN), ports="", build="0")

    def answers(self, **files: str) -> None:
        for name, text in files.items():
            (self.folder / name).write_text(text, encoding="utf-8")

    @property
    def calls(self) -> list[str]:
        calls = self.folder / "calls"
        return calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []

    def node(self, *args: str, **settings: str) -> subprocess.CompletedProcess[str]:
        path = f"{self.folder}{os.pathsep}{os.environ['PATH']}"
        return subprocess.run(
            ["node", *args],
            cwd=ROOT,
            env={"PATH": path, "TMPDIR": str(self.folder), **settings},
            capture_output=True,
            text=True,
            check=False,
        )

    def script(self, code: str) -> subprocess.CompletedProcess[str]:
        code = f"import * as trial from {TRIAL.as_uri()!r}\nconsole.log({code})"
        return self.node("--input-type=module", "--eval", code)


@pytest.fixture
def docker(tmp_path: Path) -> Docker:
    return Docker(tmp_path)


def test_a_trial_on_this_computer_is_found(docker: Docker) -> None:
    docker.answers(
        ports="127.0.0.1:8481->80/tcp\n5432/tcp\n80/tcp, 127.0.0.1:8482->443/tcp"
    )

    result = docker.script("trial.trialAddress('story-79')")

    assert result.stdout == "https://localhost:8482\n", result.stderr
    assert LABEL in docker.calls[0]


@pytest.mark.parametrize(
    "ports",
    [
        "",
        "80/tcp",
        "0.0.0.0:8443->443/tcp",
        "192.168.1.20:8443->443/tcp",
        "127.0.0.1:8443->443/tcp, [::]:8443->443/tcp",
        "127.0.0.1:8000->80/tcp",
        "127.0.0.1:8443->443/tcp\n0.0.0.0:8000->80/tcp",
        "127.0.0.1:8443->443/tcp\n127.0.0.1:9443->443/tcp",
    ],
)
def test_a_trial_others_could_reach_is_refused(docker: Docker, ports: str) -> None:
    docker.answers(ports=ports)
    code = (
        f"import {{ openTrial }} from {SIGN_IN.as_uri()!r}\nawait openTrial('story-79')"
    )

    result = docker.node("--input-type=module", "--eval", code)

    assert result.returncode != 0
    assert "running on this computer only" in result.stderr
    assert [call.split()[0] for call in docker.calls] == ["ps"]


@pytest.mark.parametrize(
    ("containers", "expected"),
    [
        ({"web": "PATH", "api": "PATH\nAUTH_MODE", "db": "PATH"}, "api"),
        ({"app": "AUTH_MODE\nPUBLIC_BASE_URL", "db": "PATH"}, "app"),
        ({"web": "NOT_AUTH_MODE", "db": "PATH"}, "found 0"),
        ({"old": "AUTH_MODE", "new": "AUTH_MODE"}, "found 2"),
    ],
)
def test_the_container_that_runs_the_api_is_found_whatever_its_service_is_called(
    docker: Docker, containers: dict[str, str], expected: str
) -> None:
    settings = {f"settings-of-{name}": text for name, text in containers.items()}
    docker.answers(running="\n".join(containers), **settings)

    result = docker.script("trial.apiContainer('story-79')")

    assert (result.returncode == 0) == (not expected.startswith("found"))
    assert expected in (result.stdout or result.stderr)
    assert LABEL in docker.calls[0]


@pytest.mark.parametrize("action", ["start", "remove"])
@pytest.mark.parametrize(
    "name", ["", "../secrets", "-x", "a b", "a\nb", "https://localhost:8443"]
)
def test_anything_but_a_plain_name_is_refused(
    docker: Docker, action: str, name: str
) -> None:
    result = docker.node(str(TRIAL), action, name)

    assert result.returncode == 1
    assert "Name the trial with" in result.stderr
    assert docker.calls == []


def test_removing_a_trial_takes_only_what_the_script_labelled(docker: Docker) -> None:
    docker.answers(filter=LABEL)

    result = docker.node(str(TRIAL), "remove", "story-79")

    assert result.returncode == 0, result.stderr
    looked, removed = docker.calls[:4], docker.calls[4:]
    assert all(LABEL in call for call in looked)
    assert "image ls --all" in looked[3]
    assert removed == [
        "rm --force --volumes ps-found",
        "network rm network-found",
        "volume rm volume-found",
        "image rm --force image-found",
    ]


@pytest.mark.parametrize("in_docker", [True, False])
def test_a_trial_started_by_hand_is_left_alone(docker: Docker, in_docker: bool) -> None:
    docker.answers(filter=PROJECT if in_docker else "nothing")
    report = docker.folder / "wellspent-try-story-79" / "report.md"
    report.parent.mkdir()
    report.write_text("mine", encoding="utf-8")

    started = docker.node(str(TRIAL), "start", "story-79")
    removed = docker.node(str(TRIAL), "remove", "story-79")

    assert "already exists" in started.stderr
    assert "hasn't started a trial" in removed.stderr
    assert started.returncode == removed.returncode == 1
    assert all(PROJECT in call or LABEL in call for call in docker.calls)
    assert [path.name for path in report.parent.iterdir()] == ["report.md"]


@pytest.mark.parametrize("port", [{"target": 80}, {"target": 80, "host_ip": "0.0.0.0"}])
def test_a_checkout_that_others_could_reach_is_not_started(
    docker: Docker, port: dict[str, object]
) -> None:
    plan = {**PLAN, "services": {"web": {"ports": [port]}}}
    docker.answers(plan=json.dumps(plan))

    started = docker.node(str(TRIAL), "start", "story-79")
    removed = docker.node(str(TRIAL), "remove", "story-79")

    assert "let other computers reach" in started.stderr
    assert not any(" up " in call for call in docker.calls)
    assert removed.returncode == 0, removed.stderr
    assert not (docker.folder / "wellspent-try-story-79").exists()


LOCAL_PORT = {"target": 80, "host_ip": "127.0.0.1"}


@pytest.mark.parametrize(
    ("service", "network", "problem"),
    [
        ({"network_mode": "host"}, {}, "web service has network_mode: host"),
        # Compose still lists the port, but Docker ignores it.
        (
            {"network_mode": "host", "ports": [LOCAL_PORT]},
            {},
            "web service has network_mode: host",
        ),
        ({"network_mode": "container:other"}, {}, "network_mode: container:other"),
        ({"network_mode": "some-network"}, {}, "network_mode: some-network"),
        ({"network_mode": "xservice:api"}, {}, "network_mode: xservice:api"),
        ({"build": {"network": "host"}}, {}, "web service's build uses network: host"),
        ({}, {"driver": "host"}, "data network has its own driver"),
        ({}, {"driver": "macvlan"}, "data network has its own driver"),
        (
            {},
            {
                "driver": "bridge",
                "driver_opts": {
                    "com.docker.network.bridge.gateway_mode_ipv4": "nat-unprotected"
                },
            },
            "data network has its own driver",
        ),
    ],
)
def test_a_checkout_that_uses_another_network_is_not_started(
    docker: Docker, service: dict[str, object], network: dict[str, object], problem: str
) -> None:
    services = {**PLAN["services"], "web": {"build": {}, **service}}
    plan = {**PLAN, "services": services, "networks": {"data": network}}
    docker.answers(plan=json.dumps(plan))

    result = docker.node(str(TRIAL), "start", "story-79")

    assert result.returncode == 1
    assert problem in result.stderr
    assert "let other computers reach" in result.stderr
    assert docker.calls[-1].endswith(" config --format json")


def test_a_service_may_use_no_network_or_share_another_service_s(
    docker: Docker,
) -> None:
    services = {
        **PLAN["services"],
        "job": {"network_mode": "none", "build": {"network": "none"}},
        "proxy": {"network_mode": "service:api"},
    }
    networks = {"data": {"driver": "bridge"}, "default": None}
    plan = {**PLAN, "services": services, "networks": networks}
    docker.answers(ports="127.0.0.1:8482->443/tcp", plan=json.dumps(plan))

    result = docker.node(str(TRIAL), "start", "story-79")

    assert result.returncode == 0, result.stderr


def test_a_checkout_that_only_runs_a_published_image_is_not_started(
    docker: Docker,
) -> None:
    plan = {
        **PLAN,
        "services": {"app": {"image": "ghcr.io/lucus-labs/wellspent:0.1.0"}},
    }
    docker.answers(plan=json.dumps(plan))

    result = docker.node(str(TRIAL), "start", "story-79")

    assert "don't build its own code" in result.stderr
    assert not any(" up " in call for call in docker.calls)


def test_updating_replaces_containers_and_networks_but_keeps_the_data(
    docker: Docker,
) -> None:
    docker.answers(ports="127.0.0.1:8482->443/tcp")
    docker.node(str(TRIAL), "start", "story-79")
    docker.answers(filter=LABEL, build="1")
    before = len(docker.calls)

    failed = docker.node(str(TRIAL), "start", "story-79")
    calls = docker.calls[before:]

    assert failed.returncode == 1
    assert [call.split()[-1] for call in calls] == ["json", "build"]

    docker.answers(build="0")
    updated = docker.node(str(TRIAL), "start", "story-79")
    calls = docker.calls[before + len(calls) :]

    assert updated.returncode == 0, updated.stderr
    assert calls[1].endswith(" build")
    changes = [call for call in calls[2:] if "--quiet" not in call.split()]
    assert changes[:3] == [
        "stop ps-found",
        "rm --force --volumes ps-found",
        "network rm network-found",
    ]
    assert changes[3].endswith(" up --detach --wait")
    assert len(changes) == 5


def test_starting_again_keeps_the_settings_and_labels_everything(
    docker: Docker,
) -> None:
    # Neither an image name nor a volume that an installed copy uses may be shared.
    app = {"build": {}, "image": "ghcr.io/lucus-labs/wellspent:0.1.0"}
    installed = {"postgres-data": {"name": "deploy_postgres-data", "external": True}}
    services = {**PLAN["services"], "api": app}
    plan = {**PLAN, "services": services, "volumes": installed}
    docker.answers(ports="127.0.0.1:8482->443/tcp", plan=json.dumps(plan))
    real = {"DATABASE_URL": "postgresql://real", "POSTGRES_PASSWORD": "real"}

    first = docker.node(str(TRIAL), "start", "story-79", **real)
    settings = (docker.folder / "settings").read_text(encoding="utf-8")
    second = docker.node(str(TRIAL), "start", "story-79")

    assert first.returncode == second.returncode == 0, first.stderr + second.stderr
    assert "real" not in settings
    assert "COMPOSE_PROJECT_NAME=wellspent-try-story-79" in settings
    assert (docker.folder / "settings").read_text(encoding="utf-8") == settings
    project = "wellspent-try-story-79"
    labels = {"labels": {"wellspent.trial": project}}
    own = {**labels, "external": False}
    saved = docker.folder / "wellspent-try-story-79" / "labels.json"
    assert json.loads(saved.read_text(encoding="utf-8")) == {
        "services": {
            "api": {**labels, "image": f"{project}-api", "build": labels},
            "db": labels,
        },
        "networks": {"data": {**own, "name": f"{project}_data"}},
        "volumes": {"postgres-data": {**own, "name": f"{project}_postgres-data"}},
    }
    compose = [call for call in docker.calls if call.startswith("compose")]
    assert all("--env-file /dev/null" in call for call in compose)
    started = [call for call in compose if " up " in call]
    assert len(started) == 2
    assert all(f"--file {saved} up " in call for call in started)


def test_only_the_settings_the_script_writes_are_used_from_a_trials_folder(
    docker: Docker,
) -> None:
    docker.answers(ports="127.0.0.1:8482->443/tcp")
    docker.node(str(TRIAL), "start", "story-79")
    saved = docker.folder / "wellspent-try-story-79" / "settings.json"
    written = json.loads(saved.read_text(encoding="utf-8"))
    # A trial from an older checkout has settings that aren't used any more.
    older = {**written, "GATEWAY_SUBNET": "172.30.9.0/24", "ANOTHER": "value"}
    saved.write_text(json.dumps(older), encoding="utf-8")

    result = docker.node(str(TRIAL), "start", "story-79")
    used = (docker.folder / "settings").read_text(encoding="utf-8").splitlines()

    assert result.returncode == 0, result.stderr
    assert {f"{name}={value}" for name, value in written.items()} <= set(used)
    assert not any(line.startswith(("GATEWAY_SUBNET=", "ANOTHER=")) for line in used)


@pytest.mark.parametrize("value", [None, 8000, ["8000"]])
def test_a_trial_with_a_missing_or_wrong_setting_is_not_started(
    docker: Docker, value: object
) -> None:
    docker.answers(ports="127.0.0.1:8482->443/tcp")
    docker.node(str(TRIAL), "start", "story-79")
    saved = docker.folder / "wellspent-try-story-79" / "settings.json"
    settings = json.loads(saved.read_text(encoding="utf-8"))
    saved.write_text(json.dumps({**settings, "APP_PORT": value}), encoding="utf-8")
    before = docker.calls

    result = docker.node(str(TRIAL), "start", "story-79")

    assert result.returncode == 1
    assert "has no usable APP_PORT" in result.stderr
    assert settings["POSTGRES_PASSWORD"] not in result.stderr
    assert docker.calls == before


def test_only_the_owner_can_read_a_trials_secrets(docker: Docker) -> None:
    docker.answers(ports="127.0.0.1:8482->443/tcp")

    result = docker.node(str(TRIAL), "start", "story-79")

    assert result.returncode == 0, result.stderr
    folder = docker.folder / "wellspent-try-story-79"
    for path in (folder, *(folder / name for name in ("csrf", "settings.json"))):
        assert path.stat().st_mode & 0o077 == 0, path.name


@pytest.mark.parametrize("action", ["start", "remove"])
@pytest.mark.parametrize(
    "problem", ["link", "file", "group", "everyone", "owner", "no marker"]
)
def test_who_owns_a_trials_folder_is_checked_before_using_it(
    docker: Docker, action: str, problem: str
) -> None:
    docker.answers(ports="127.0.0.1:8482->443/tcp")
    docker.node(str(TRIAL), "start", "story-79")
    folder = docker.folder / "wellspent-try-story-79"
    kept = folder
    owner = "process.getuid()"
    if problem == "link":
        kept = folder.rename(docker.folder / "elsewhere")
        folder.symlink_to(kept)
    elif problem == "file":
        kept = folder.rename(docker.folder / "elsewhere")
        folder.write_text("mine", encoding="utf-8")
    elif problem == "owner":
        owner = "process.getuid() + 1"
    else:
        folder.chmod(0o720 if problem == "group" else 0o702)
    if problem == "no marker":
        # The answer is the same, so it can't have come from the marker.
        (folder / "made-by-trial.mjs").unlink()
    docker.answers(filter=LABEL)
    before = docker.calls
    code = (
        f"import * as trial from {TRIAL.as_uri()!r}\nconst uid = {owner}\n"
        f"process.getuid = () => uid\nawait trial.{action}Trial('story-79')"
    )

    result = docker.node("--input-type=module", "--eval", code)

    assert result.returncode == 1
    assert "that you own and only you can change" in result.stderr
    assert docker.calls == before
    assert folder.exists()
    assert (kept / "settings.json").exists()


def test_a_trial_gets_network_ranges_nothing_else_uses(docker: Docker) -> None:
    taken = ["172.30.0.0/16", "172.31.0.0/17", "172.31.128.0/18"]
    taken += [
        "172.31.192.0/19",
        "172.31.224.0/20",
        "172.31.240.0/21",
        "172.31.248.0/22",
        "172.31.252.0/23",
        "172.31.255.0/25",
    ]

    result = docker.script(f"trial.freeNetwork({taken})")

    assert result.stdout == "172.31.254\n", result.stderr


def test_a_trial_never_takes_the_ranges_an_installed_copy_uses(docker: Docker) -> None:
    taken = ["172.30.0.0/19", "172.30.32.0/20", "172.30.48.0/21", "172.30.56.0/24"]
    taken += ["172.30.60.0/22", "172.30.64.0/18", "172.30.128.0/17", "172.31.0.0/16"]

    result = docker.script(f"trial.freeNetwork({taken})")

    assert result.stdout == "172.30.59\n", result.stderr
