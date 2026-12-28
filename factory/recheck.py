"""Run the gate again when an approval changes, so an old pass can't linger.

Changing an issue doesn't start a check on the pull requests that rely on it. This
finds those pull requests and re-runs their latest gate run. It decides nothing.
"""

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from factory.gate import BASE, design_numbers
from factory.github import GitHub, GitHubError

GATE_WORKFLOW = "factory-gate.yml"


def affected_pull_requests(
    github: GitHub, event: dict[str, Any]
) -> list[dict[str, Any]]:
    if "comment" in event:
        pulls = [github.get(f"/pulls/{int(event['issue']['number'])}")]
    else:
        # Every PR that names a design, not only this one. A feature's approval affects
        # PRs that name its designs, and another design can add a note about shared paths.
        pulls = [
            pull
            for pull in github.get_all(f"/pulls?state=open&base={BASE}")
            if design_numbers(pull["body"])
        ]
    return [
        pull
        for pull in pulls
        if pull["state"] == "open"
        and pull["base"]["ref"] == BASE
        and pull["head"]["repo"]
        and pull["head"]["repo"]["full_name"] == github.repo
    ]


def rerun_gate(
    github: GitHub, head_sha: str, tries: int = 30, wait: float = 10
) -> None:
    """Re-run the newest gate run for a commit, after any current run finishes.

    A run in progress may have read the approval before it changed.
    """
    for attempt in range(tries):
        if attempt:
            time.sleep(wait)
        runs = github.get(
            f"/actions/workflows/{GATE_WORKFLOW}/runs"
            f"?event=pull_request_target&head_sha={head_sha}&per_page=100"
        )["workflow_runs"]
        if not runs:
            raise GitHubError(f"No gate run exists for commit {head_sha}.")
        if all(run["status"] == "completed" for run in runs):
            newest = max(runs, key=lambda run: run["id"])
            github.request(
                "POST", f"/repos/{github.repo}/actions/runs/{newest['id']}/rerun"
            )
            return
    raise GitHubError(f"The gate run for commit {head_sha} didn't finish in time.")


def main() -> int:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text("utf-8"))
    failed = False
    try:
        github = GitHub.from_environment()
        pulls = affected_pull_requests(github, event)
    except GitHubError as error:
        print(f"Couldn't find the affected pull requests: {error}")
        return 1
    for pull in pulls:
        number = int(pull["number"])
        try:
            rerun_gate(github, pull["head"]["sha"])
            print(f"Started the gate again for #{number}.")
        except GitHubError as error:
            failed = True
            print(f"#{number}: {error} Edit its description to start a new check.")
    if not pulls:
        print("No open pull request depends on this approval.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
