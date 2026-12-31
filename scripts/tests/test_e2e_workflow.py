"""Check the browser test workflow's selection and isolation contract."""

import re
from pathlib import Path

import yaml  # type: ignore[import-untyped]

ROOT = Path(__file__).resolve().parents[2]


def test_browser_workflow_defaults_to_smoke_and_allows_explicit_groups() -> None:
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/e2e.yml").read_text(encoding="utf-8")
    )
    triggers = workflow[True]
    assert {"pull_request", "merge_group", "push", "workflow_dispatch"} <= set(triggers)
    group = triggers["workflow_dispatch"]["inputs"]["group"]
    assert group["default"] == "smoke"
    assert group["options"] == ["smoke", "release", "accessibility", "all"]

    job = workflow["jobs"]["browser"]
    assert workflow["permissions"] == {"contents": "read"}
    assert job["env"]["E2E_GROUP"] == "${{ inputs.group || 'smoke' }}"
    steps = job["steps"]
    assert steps[0]["with"]["persist-credentials"] is False
    actions = [step["uses"] for step in steps if "uses" in step]
    assert len(actions) == 2
    assert all(
        re.fullmatch(r"actions/(checkout|setup-node)@[0-9a-f]{40}", action)
        for action in actions
    )
    run = next(
        step["run"]
        for step in steps
        if step.get("name") == "Run selected browser tests"
    )
    assert "smoke|release|accessibility|all)" in run
    assert '*) echo "Unsupported browser test group"' in run
    assert "${{" not in run


def test_browser_workflow_removes_only_its_named_trial_after_attempting_start() -> None:
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/e2e.yml").read_text(encoding="utf-8")
    )
    job = workflow["jobs"]["browser"]
    assert (
        job["env"]["E2E_TRIAL"] == "ci-${{ github.run_id }}-${{ github.run_attempt }}"
    )
    steps = job["steps"]
    start = next(step for step in steps if step.get("id") == "trial")
    remove = next(step for step in steps if step.get("name") == "Remove isolated trial")
    assert start["run"].endswith('trial.mjs start "$E2E_TRIAL"')
    assert remove["run"].endswith('trial.mjs remove "$E2E_TRIAL"')
    assert "always()" in remove["if"]
