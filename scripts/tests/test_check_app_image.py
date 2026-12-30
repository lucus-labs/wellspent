"""The image check must run in CI, clean up after itself and only itself, and say what failed."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

from scripts import check_app_image as check

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_app_image.py"
RUNS_IT = "python scripts/check_app_image.py "

# Keeps a list of made-up containers, networks and volumes, each with the label it has. The
# first start fails or waits, so a test can see what the script does next.
DOCKER = """#!/bin/sh
here=$(dirname "$0")
echo "$*" >> "$here/calls"
case "$*" in
  "network inspect"*) echo 172.30.1.0/24 ;;
  "network ls --quiet") echo some-network ;;
  *" ls "*)
    for wanted; do :; done
    kind=$1
    while read -r name label; do
      case "$name" in "$kind"*) [ "label=$label" != "$wanted" ] || echo "$name" ;; esac
    done < "$here/things"
    ;;
  *" rm "*)
    for name; do :; done
    grep -v "^$name " "$here/things" > "$here/left"
    mv "$here/left" "$here/things"
    ;;
  compose*" ps "*) echo container-app ;;
  logs*) echo "log line with $(cat "$here/password")" ;;
  compose*" up "*)
    while [ "$1" != --project-name ]; do shift; done
    label="wellspent.image-check=$2"
    for name in container-app network-data volume-data; do
      echo "$name $label" >> "$here/things"
    done
    while [ "$1" != --file ] || [ "${2%override.json}" = "$2" ]; do shift; done
    cat "$(dirname "$2")/postgres_password" > "$here/password"
    dirname "$2" > "$here/folder"
    touch "$here/started"
    [ ! -e "$here/wait" ] || exec sleep 30
    echo "it broke" >&2
    exit 1
    ;;
esac
"""
# These must stay, however much they look like what the script makes.
OTHERS = [
    "container-installed com.docker.compose.project=deploy",
    "volume-installed com.docker.compose.project=deploy",
    "container-trial wellspent.trial=wellspent-try-story-79",
    "network-other wellspent.image-check=wellspent-check-another",
    "container-other wellspent.image-check",
]


class Docker:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        (folder / "docker").write_text(DOCKER, encoding="utf-8")
        (folder / "docker").chmod(0o755)
        (folder / "things").write_text("\n".join(OTHERS) + "\n", encoding="utf-8")

    def read(self, name: str) -> str:
        return (self.folder / name).read_text(encoding="utf-8")

    def start(self) -> subprocess.Popen[str]:
        path = f"{self.folder}{os.pathsep}{os.environ['PATH']}"
        return subprocess.Popen(
            [sys.executable, str(SCRIPT), "made-up-image"],
            env={"PATH": path, "TMPDIR": str(self.folder)},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def left(self) -> list[str]:
        return self.read("things").splitlines()


@pytest.fixture
def docker(tmp_path: Path) -> Docker:
    return Docker(tmp_path)


def test_a_failure_is_named_and_everything_it_started_is_removed(
    docker: Docker,
) -> None:
    process = docker.start()
    output, errors = process.communicate(timeout=60)

    assert process.returncode == 1
    assert "The app image works" not in output
    assert "FAIL: start with a public path, sign-in and passwords in files" in errors
    assert "it broke" in errors
    # Even a made-up password isn't shown.
    assert "log line with (made-up postgres)" in errors
    assert docker.read("password") not in errors
    assert docker.left() == OTHERS
    assert not Path(docker.read("folder").strip()).exists()


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM])
def test_stopping_the_script_removes_everything_it_started(
    docker: Docker, number: signal.Signals
) -> None:
    (docker.folder / "wait").touch()
    process = docker.start()
    end = time.monotonic() + 30
    while not (docker.folder / "started").exists():
        assert time.monotonic() < end and process.poll() is None
        time.sleep(0.05)

    process.send_signal(number)
    _, errors = process.communicate(timeout=60)

    assert process.returncode == 1
    assert f"Stopped by {number.name} during: start with a public path" in errors
    assert docker.left() == OTHERS
    assert not Path(docker.read("folder").strip()).exists()


def test_every_command_names_its_own_project(docker: Docker) -> None:
    """Without that, one could replace an installed copy, whose project is "deploy"."""
    docker.start().communicate(timeout=60)
    calls = docker.read("calls").splitlines()
    compose = [call.split() for call in calls if call.startswith("compose ")]
    assert compose
    names = {call[call.index("--project-name") + 1] for call in compose}
    assert len(names) == 1
    assert names.pop().startswith("wellspent-check-")
    assert not any("prune" in call for call in calls)


def test_no_image_is_an_error() -> None:
    for arguments in ([], ["--help"], ["one", "two"]):
        assert check.main(arguments) == 2


def test_something_left_behind_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check.time, "sleep", lambda _: None)
    monkeypatch.setattr(check, "docker", lambda *_: "stuck")
    with pytest.raises(check.CheckFailed, match="is left"):
        check.remove_labelled("wellspent.image-check=made-up")


def test_only_a_clear_no_means_a_user_cant_read_a_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[tuple[str, ...]] = []
    answer = ""

    def docker(*arguments: str) -> str:
        calls.append(arguments)
        return answer

    image = check.ImageCheck("made-up-image", tmp_path)
    monkeypatch.setattr(image, "app", lambda: "container-app")
    monkeypatch.setattr(check, "docker", docker)
    for answer, expected in (("0", True), ("1", False)):
        assert image.can_read(33, "/run/secrets/auth_csrf") is expected
    assert calls[0][:4] == ("exec", "--user", "33", "container-app")
    for answer in ("", "2", "127", "1\n1"):
        with pytest.raises(check.CheckFailed, match="Asking who can read"):
            image.can_read(33, "/run/secrets/auth_csrf")

    def fails(*_: str) -> str:
        raise check.CheckFailed("docker exec failed: no such container")

    monkeypatch.setattr(check, "docker", fails)
    with pytest.raises(check.CheckFailed, match="docker exec failed"):
        image.can_read(33, "/run/secrets/auth_csrf")


def test_a_network_range_in_use_is_never_chosen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    free = "172.31.9"
    taken = [f"172.{30 + n // 256}.{n % 256}.0/24" for n in range(512)]
    taken.remove(f"{free}.0/24")
    assert check.free_network([*taken, "fd00::/64"]) == free
    # An installed copy may be stopped, so Docker doesn't always show its networks.
    for installed in ("172.30.57.0/24", "172.30.58.0/24"):
        taken.remove(installed)
    assert check.free_network(taken) == free
    with pytest.raises(check.CheckFailed, match="No network range"):
        check.free_network(["172.30.0.0/15"])


def workflow() -> dict[str, Any]:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    return dict(yaml.safe_load(text))


def runs_the_check(job: dict[str, Any], image: str) -> bool:
    """Say whether the job builds this image, checks it, and fails if the check does."""
    if "if" in job or "continue-on-error" in job or "needs" in job:
        return False
    built = False
    for step in job["steps"]:
        command = step.get("run", "").strip()
        if {"if", "continue-on-error", "shell"} & set(step):
            continue
        if image == "deploy-app":
            built |= command.startswith(
                "docker compose -f deploy/docker-compose.yml up --build"
            )
        else:
            built |= command == f"docker build --tag {image} ."
        # The whole command, so nothing after it can hide its result.
        if command == RUNS_IT + image:
            return built
    return False


JOBS = {
    "Build container images": ("ubuntu-latest", "deploy-app"),
    "Check the image on ARM64": ("ubuntu-24.04-arm", "wellspent-check"),
}


@pytest.mark.parametrize("name", JOBS)
def test_ci_checks_the_image_and_can_fail(name: str) -> None:
    computer, image = JOBS[name]
    [job] = [job for job in workflow()["jobs"].values() if job["name"] == name]
    assert job["runs-on"] == computer
    assert runs_the_check(job, image)

    # The same check must notice each way of losing the script or its result.
    [step] = [step for step in job["steps"] if RUNS_IT in step.get("run", "")]
    whole = dict(step)
    for change in (
        {"run": "true"},
        {"run": f"{whole['run']} || true"},
        {"run": f"{whole['run']}; true"},
        {"run": f"{RUNS_IT}another-image"},
        {"continue-on-error": True},
        {"if": "failure()"},
    ):
        step.update(change)
        assert not runs_the_check(job, image), change
        step.clear()
        step.update(whole)
    assert not runs_the_check({**job, "continue-on-error": True}, image)
    assert not runs_the_check({**job, "if": "false"}, image)
