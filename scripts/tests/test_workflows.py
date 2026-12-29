"""Fail when a required check is removed, renamed or made unable to fail."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

from factory.policy import Policy
from factory.recheck import affected_pull_requests
from factory.tests.fakes import FakeGitHub

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
PULL_REQUEST_ONLY = "github.event_name == 'pull_request'"
ALLOWED_CONDITIONS = {
    "Clean-clone build": PULL_REQUEST_ONLY,
    "Dependency review": (f"{PULL_REQUEST_ONLY} && !github.event.repository.private"),
}
PYTEST = (
    "pytest factory/tests scripts/tests deploy/tests src/api/tests src/api/app "
    "src/engine/tests src/taxdata/tests tests"
)
# What each check must still run. Add to this list when a check gains a step.
MUST_RUN = {
    "Clean-clone build": ["./scripts/build.sh"],
    "Lint and type check": [
        "ruff check",
        "ruff format --check",
        "mypy factory scripts",
        "scripts/check_engine_boundary.py",
        "scripts/check_feature_boundary.py",
        "npm run test:run",
        "npm run build",
    ],
    "Tests and Compose": [
        PYTEST,
        "docker compose -f deploy/docker-compose.yml config",
    ],
    "Build container images": [
        # The test below checks that this builds every Dockerfile.
        "docker compose -f deploy/docker-compose.yml up --build",
        "scripts/check_network_isolation.sh",
    ],
    "Dependency scan": ["pip-audit", "npm audit"],
    "Dependency review": ["actions/dependency-review-action@"],
    "Secret scan": ["sha256sum --check", "scripts/scan_secrets.py"],
    "Factory gate": ["python -m factory.gate"],
}


def load(path: Path) -> dict[Any, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def jobs() -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for path in sorted(WORKFLOWS.glob("*.y*ml")):
        for job in load(path)["jobs"].values():
            assert job["name"] not in found, f"two jobs are named {job['name']}"
            found[job["name"]] = job
    return found


def required_checks() -> list[str]:
    policy = json.loads((ROOT / "factory" / "policy.json").read_text(encoding="utf-8"))
    return policy["required_checks"]


def test_every_required_check_is_described_here() -> None:
    assert set(required_checks()) == set(MUST_RUN)


@pytest.mark.parametrize("name", list(MUST_RUN))
def test_required_check_still_runs_and_can_fail(name: str) -> None:
    job = jobs()[name]
    assert job.get("if") == ALLOWED_CONDITIONS.get(name)
    assert "continue-on-error" not in job
    commands = []
    for step in job["steps"]:
        assert "continue-on-error" not in step, step
        command = step.get("run", step.get("uses", ""))
        assert "|| true" not in command, step
        if "if" not in step:
            commands.append(command)
    for expected in MUST_RUN[name]:
        assert any(expected in command for command in commands), expected


def built_by(compose: dict[str, Any], folder: str) -> set[str]:
    built = set()
    for service in compose["services"].values():
        build = service.get("build")
        # A plain "up" leaves out a service that has a profile.
        if not build or "profiles" in service:
            continue
        if isinstance(build, str):
            build = {"context": build}
        dockerfile = build.get("dockerfile", "Dockerfile")
        built.add(os.path.normpath(os.path.join(folder, build["context"], dockerfile)))
    return built


def test_every_dockerfile_in_the_repository_is_built() -> None:
    names = [":(glob)**/Dockerfile*", ":(glob)**/*.Dockerfile"]
    listed = subprocess.run(
        ["git", "ls-files", "--", *names],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    dockerfiles = {path for path in listed if not path.endswith(".dockerignore")}

    assert dockerfiles
    compose = load(ROOT / "deploy" / "docker-compose.yml")
    assert dockerfiles <= built_by(compose, "deploy")


def test_only_a_dockerfile_that_compose_builds_counts() -> None:
    services = {
        "app": {"build": ".."},
        "api": {"build": {"context": "..", "dockerfile": "src/api/Dockerfile"}},
        "tool": {"build": "../tool", "profiles": ["tools"]},
        "db": {"image": "postgres:18"},
    }

    assert built_by({"services": services}, "deploy") == {
        "Dockerfile",
        "src/api/Dockerfile",
    }


def publishing_problems(workflow: dict[Any, Any]) -> list[str]:
    """Say which rules a workflow that can publish an image breaks."""
    everywhere = workflow.get("permissions")
    named = workflow["jobs"].values()
    asked = [job["permissions"] for job in named if "permissions" in job]
    if not any(
        access == "write-all"
        or (isinstance(access, dict) and access.get("packages") == "write")
        for access in (everywhere, *asked)
    ):
        return []

    problems = []
    if workflow.get(True) != {"release": {"types": ["published"]}}:
        problems.append("trigger")

    read = {"contents": "read"}
    publish = {**read, "packages": "write"}
    others = [access for access in asked if access != publish]
    if len(asked) - len(others) != 1 or any(
        access not in (read, {}) for access in (everywhere, *others)
    ):
        problems.append("permissions")

    # Any other mention counts, such as "secrets: inherit" or "toJSON(secrets)".
    other_secret = r"\bsecrets\b(?!\.GITHUB_TOKEN\b)"
    if re.search(other_secret, json.dumps(workflow, default=str), re.IGNORECASE):
        problems.append("secret")

    steps = [step for job in named for step in job.get("steps", [])]
    trusted = r"(actions|github)/.*|.*@[0-9a-f]{40}"
    used = [item["uses"] for item in (*named, *steps) if "uses" in item]
    if not all(re.fullmatch(trusted, action) for action in used):
        problems.append("action")
    if any("${{" in step.get("run", "") for step in steps):
        problems.append("command")
    return problems


@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.y*ml")), ids=lambda p: p.name)
def test_a_workflow_that_publishes_follows_the_publishing_rules(path: Path) -> None:
    assert publishing_problems(load(path)) == []


PUBLISHES = f"""
on:
  release:
    types: [published]
permissions:
  contents: read
jobs:
  check:
    steps:
      - uses: actions/checkout@v4
  publish:
    permissions:
      contents: read
      packages: write
    steps:
      - uses: docker/login-action@{"a" * 40}
        with:
          password: ${{{{ secrets.GITHUB_TOKEN }}}}
      - env:
          TAG: ${{{{ github.event.release.tag_name }}}}
        run: ./publish.sh "$TAG"
"""
JOB = "      contents: read\n      packages: write"


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("types: [published]", "types: [published, edited]", "trigger"),
        ("    types: [published]", "  push:", "trigger"),
        ("permissions:\n  contents: read\njobs", "jobs", "permissions"),
        ("  contents: read\njobs", "  packages: write\njobs", "permissions"),
        (
            "permissions:\n  contents: read\njobs",
            "permissions: write-all\njobs",
            "permissions",
        ),
        (JOB, f"{JOB}\n      id-token: write", "permissions"),
        ("  check:", f"  check:\n    permissions:\n{JOB}", "permissions"),
        ("secrets.GITHUB_TOKEN", "secrets.GITHUB_TOKEN || secrets.PAT", "secret"),
        ("secrets.GITHUB_TOKEN", "secrets['PAT']", "secret"),
        ("  check:", "  check:\n    secrets: inherit", "secret"),
        ("a" * 40, "v3", "action"),
        ("a" * 40, "a" * 7, "action"),
        (
            "  check:",
            "  check:\n    uses: someone/else/.github/workflows/x.yml@v1",
            "action",
        ),
        ('"$TAG"', "${{ github.event.release.tag_name }}", "command"),
    ],
)
def test_each_publishing_rule_is_enforced(old: str, new: str, problem: str) -> None:
    assert publishing_problems(yaml.safe_load(PUBLISHES)) == []
    assert PUBLISHES.count(old) == 1

    broken = yaml.safe_load(PUBLISHES.replace(old, new))

    assert publishing_problems(broken) == [problem]


def test_ci_runs_on_every_pull_request() -> None:
    # YAML reads the key "on" as true.
    triggers = load(WORKFLOWS / "ci.yml")[True]
    assert "pull_request" in triggers
    assert triggers["pull_request"] is None


def test_workflows_that_trust_main_never_use_pull_request_code() -> None:
    gate = load(WORKFLOWS / "factory-gate.yml")
    recheck = load(WORKFLOWS / "factory-recheck.yml")

    assert "pull_request_target" in gate[True]
    assert set(gate["permissions"].values()) == {"read"}
    assert {k for k, v in recheck["permissions"].items() if v != "read"} == {"actions"}
    for workflow in (gate, recheck):
        for job in workflow["jobs"].values():
            assert "permissions" not in job
            for step in job["steps"]:
                # Event text in a command would let its author run code.
                assert "${{" not in step.get("run", "")
                if step.get("uses", "").startswith("actions/checkout@"):
                    assert step["with"]["ref"] == "main"
                    assert step["with"]["persist-credentials"] is False


def test_changing_either_approval_runs_the_gate_again() -> None:
    recheck = load(WORKFLOWS / "factory-recheck.yml")
    assert {"labeled", "unlabeled", "edited"} <= set(recheck[True]["issues"]["types"])
    condition = " ".join(recheck["jobs"]["recheck"]["if"].split())
    labels = Policy.load().labels
    for label in (labels["feature_approved"], labels["design_approved"]):
        # The first covers adding and removing it, and the second covers edits.
        assert f"github.event.label.name == '{label}' ||" in condition
        assert f"contains(github.event.issue.labels.*.name, '{label}')" in condition
    assert set(re.findall(r"'(factory:[^']+)'", condition)) == {
        labels["feature_approved"],
        labels["design_approved"],
    }

    github = FakeGitHub()
    github.add_pull(21, [], body="Design: #13")
    github.add_pull(22, [], body="Tidies a page")
    for issue in (12, 13):
        event = {"issue": {"number": issue}}
        assert [pull["number"] for pull in affected_pull_requests(github, event)] == [
            21
        ]
