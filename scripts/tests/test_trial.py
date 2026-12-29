from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TRIAL = ROOT / ".github" / "skills" / "designs-and-stories" / "trial.mjs"
LABEL = "label=wellspent.trial=wellspent-try-story-79"
PROJECT = "label=com.docker.compose.project=wellspent-try-story-79"

# Answers with the files beside it, and records each command and the settings it was given.
DOCKER = """#!/bin/sh
here=$(dirname "$0")
echo "$*" >> "$here/calls"
case "$*" in
  *" config "*) cat "$here/plan" ;;
  compose*) env > "$here/settings" ;;
  *local-https*) cat "$here/ports" ;;
  *"$(cat "$here/filter")"*) echo "$1-found" ;;
esac
"""
PLAN = {
    "services": {"api": {"build": {}}, "db": {}},
    "networks": {"data": {}},
    "volumes": {"postgres-data": {}},
}


class Docker:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        docker = folder / "docker"
        docker.write_text(DOCKER, encoding="utf-8")
        docker.chmod(0o755)
        self.answers(filter="nothing", plan=json.dumps(PLAN), ports="")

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
    docker.answers(ports="80/tcp, 127.0.0.1:8482->443/tcp")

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
    ],
)
def test_a_trial_others_could_reach_is_refused(docker: Docker, ports: str) -> None:
    docker.answers(ports=ports)

    result = docker.script("trial.trialAddress('story-79')")

    assert result.returncode != 0
    assert "running on this computer only" in result.stderr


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
    assert removed == [
        "rm --force --volumes ps-found",
        "network rm network-found",
        "volume rm volume-found",
        "image rm --force image-found",
    ]


def test_a_trial_started_by_hand_is_left_alone(docker: Docker) -> None:
    docker.answers(filter=PROJECT)

    started = docker.node(str(TRIAL), "start", "story-79")
    removed = docker.node(str(TRIAL), "remove", "story-79")

    assert "already exists" in started.stderr
    assert "hasn't started a trial" in removed.stderr
    assert started.returncode == removed.returncode == 1
    assert all(PROJECT in call or LABEL in call for call in docker.calls)


def test_starting_again_keeps_the_settings_and_labels_everything(
    docker: Docker,
) -> None:
    docker.answers(ports="127.0.0.1:8482->443/tcp")
    real = {"DATABASE_URL": "postgresql://real", "POSTGRES_PASSWORD": "real"}

    first = docker.node(str(TRIAL), "start", "story-79", **real)
    settings = (docker.folder / "settings").read_text(encoding="utf-8")
    second = docker.node(str(TRIAL), "start", "story-79")

    assert first.returncode == second.returncode == 0, first.stderr + second.stderr
    assert "real" not in settings
    assert "COMPOSE_PROJECT_NAME=wellspent-try-story-79" in settings
    assert (docker.folder / "settings").read_text(encoding="utf-8") == settings
    labels = {"labels": {"wellspent.trial": "wellspent-try-story-79"}}
    saved = docker.folder / "wellspent-try-story-79" / "labels.json"
    assert json.loads(saved.read_text(encoding="utf-8")) == {
        "services": {"api": {**labels, "build": labels}, "db": labels},
        "networks": {"data": labels},
        "volumes": {"postgres-data": labels},
    }


def test_a_trial_gets_network_ranges_nothing_else_uses(docker: Docker) -> None:
    taken = ["172.30.0.0/17", "172.30.128.0/18", "172.31.192.0/19", "172.31.224.0/20"]
    taken += [
        "172.31.240.0/21",
        "172.31.248.0/22",
        "172.31.252.0/23",
        "172.31.255.0/25",
    ]

    result = docker.script(f"trial.freeNetworks({taken}).join()")

    assert result.stdout == "172.30.254,172.31.254\n", result.stderr
