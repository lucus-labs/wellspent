"""Fail when a required check is removed, renamed or made unable to fail."""

from __future__ import annotations

import json
import re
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
        "src/web/Dockerfile",
        "src/api/Dockerfile",
        "docker compose -f deploy/docker-compose.yml up",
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
