"""Check the merge report's workflow, and whose comments start it and the recheck."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

from factory.policy import Policy

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
TEXT = (WORKFLOWS / "factory-merge.yml").read_text(encoding="utf-8")
WORKFLOW = yaml.safe_load(TEXT)
# YAML reads the key "on" as true.
TRIGGERS: dict[str, Any] = WORKFLOW[True]
[JOB] = WORKFLOW["jobs"].values()
CONDITION = " ".join(JOB["if"].split())


def test_it_can_only_read() -> None:
    assert WORKFLOW["permissions"] == {
        "actions": "read",
        "contents": "read",
        "issues": "read",
        "pull-requests": "read",
    }
    assert not {"permissions", "environment", "secrets", "uses"} & JOB.keys()
    assert "secrets" not in TEXT
    assert re.findall(r"\$\{\{.*?\}\}", TEXT) == ["${{ github.token }}"]


def test_it_runs_only_the_report_from_main() -> None:
    checkout, python, report = JOB["steps"]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"]["ref"] == "main"
    assert checkout["with"]["persist-credentials"] is False
    assert python["uses"].startswith("actions/setup-python@")
    for step in (checkout, python):
        assert re.search(r"@[0-9a-f]{40}$", step["uses"])
    assert report["run"] == "python -m factory.merge"
    assert report["env"] == {"GITHUB_TOKEN": "${{ github.token }}"}
    assert CONDITION.startswith("github.ref == 'refs/heads/main' && (")


def test_runs_never_overlap_and_skipped_events_dont_replace_a_waiting_run() -> None:
    assert JOB["concurrency"] == {"group": "factory-merge", "cancel-in-progress": False}
    assert "concurrency" not in WORKFLOW


@pytest.mark.parametrize("name", ["factory-merge.yml", "factory-recheck.yml"])
def test_only_the_owners_comments_start_a_run(name: str) -> None:
    workflow = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    [job] = workflow["jobs"].values()
    assert (
        "github.event.issue.pull_request && "
        f"github.event.comment.user.login == '{Policy.load().owner}' && ("
    ) in " ".join(job["if"].split())


def test_it_runs_when_something_it_reads_changes() -> None:
    assert set(TRIGGERS) == {
        "workflow_run",
        "issue_comment",
        "issues",
        "push",
        "schedule",
        "workflow_dispatch",
    }
    names = {
        yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))["name"]
        for name in ("ci.yml", "factory-gate.yml")
    }
    assert set(TRIGGERS["workflow_run"]["workflows"]) == names
    assert TRIGGERS["workflow_run"]["types"] == ["completed"]
    assert TRIGGERS["push"] == {"branches": ["main"]}
    assert set(TRIGGERS["issues"]["types"]) == {"labeled", "unlabeled"}
    paused = Policy.load().labels["paused"]
    assert f"github.event.label.name == '{paused}'" in CONDITION
    assert f"github.event.label.name == '{Policy.load().labels['stop']}'" in CONDITION
    assert set(TRIGGERS["issue_comment"]["types"]) == {"created", "edited", "deleted"}
    for command in ("/qa-passed", "/qa-failed", "/factory-approve"):
        for text in ("comment.body", "changes.body.from"):
            assert f"contains(github.event.{text}, '{command}')" in CONDITION
    for command in ("/factory-stop", "/factory-resume"):
        for text in ("comment.body", "changes.body.from"):
            assert f"contains(github.event.{text}, '{command}')" in CONDITION
