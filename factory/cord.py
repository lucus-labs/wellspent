"""Read the andon cord: the owner's way to stop one item or the whole line.

Only the owner's labels and comments count. This runs in trusted code (the gate, the
picker and the merge report), so a stop never depends on an agent's good behaviour.
It only reads. Every function returns why something is stopped, or nothing.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from factory.github import GitHub
from factory.policy import Policy, same_login

STOP_COMMAND = "/factory-stop"
RESUME_COMMAND = "/factory-resume"
LINE_WORD = "all"
STOP_REPORT = "## Stop report"
CI_WORKFLOW = "ci.yml"
# The jobs that report on the gate itself would only repeat its own result.
IGNORED_JOBS = {"Factory gate", "Factory gate for the merge queue", "Factory result"}
LOOK_BACK = 10


def _first_line(body: str | None) -> str:
    lines = (body or "").strip().splitlines()
    return lines[0].strip() if lines else ""


def _command(line: str, command: str) -> str | None:
    """Return what follows a command on a line, or None if the line isn't that command."""
    if line == command:
        return ""
    if line.startswith(command) and line[len(command)].isspace():
        return line[len(command) :].strip()
    return None


def owner_commands(
    github: GitHub, policy: Policy, number: int
) -> tuple[tuple[str, str] | None, str | None]:
    """Return the owner's newest stop (time, text) and newest resume time on an issue.

    Only a comment's first line counts, so quoting a command doesn't run it.
    """
    stop: tuple[str, str] | None = None
    resume: str | None = None
    for comment in github.get_all(f"/issues/{number}/comments"):
        if not same_login(comment["user"], policy.owner):
            continue
        line = _first_line(comment["body"])
        if (text := _command(line, STOP_COMMAND)) is not None:
            stop = (comment["created_at"], text)
        elif _command(line, RESUME_COMMAND) is not None:
            resume = comment["created_at"]
    return stop, resume


def owner_label_time(
    github: GitHub, policy: Policy, number: int, label: str
) -> str | None:
    """Return when the owner added a label, if it's still on and they added it."""
    added = None
    for event in github.get_all(f"/issues/{number}/events"):
        by_owner = same_login(event["actor"], policy.owner)
        if event["event"] == "labeled" and event["label"]["name"] == label:
            if by_owner:
                added = event["created_at"]
        elif event["event"] == "unlabeled" and event["label"]["name"] == label:
            # Only the owner can lift a stop, so a stranger removing it changes nothing.
            added = None if by_owner else added
    return added


def stop_on_issue(
    github: GitHub,
    policy: Policy,
    number: int,
    labels: set[str],
    *,
    label: str,
    line: bool = False,
) -> str | None:
    """Return why one issue or pull request is stopped, unless the owner resumed it.

    On the pause issue, `/factory-stop all` stops the line. Anywhere else, any text
    after `/factory-stop` is the reason. A resume only counts if it's newer.
    """
    stops: list[tuple[str, str]] = []
    if at := owner_label_time(github, policy, number, label):
        stops.append((at, f"it has the `{label}` label from @{policy.owner}"))
    comment_stop, resumed = owner_commands(github, policy, number)
    if comment_stop is not None:
        at, text = comment_stop
        if not line or text.casefold() == LINE_WORD:
            stops.append((at, f"@{policy.owner} commented `{STOP_COMMAND} {text}`"))
    # The same second counts as stopped, because a late resume is the safer mistake.
    active = [why for at, why in stops if resumed is None or at >= resumed]
    return active[-1] if active else None


def line_stop(github: GitHub, policy: Policy) -> str | None:
    """Return why the whole line is stopped."""
    label = policy.labels["paused"]
    for issue in github.get_all(f"/issues?state=all&labels={label}"):
        names = {item["name"] for item in issue["labels"]}
        if why := stop_on_issue(
            github, policy, int(issue["number"]), names, label=label
        ):
            return f"The factory is paused: #{issue['number']}: {why}."
    pause = int(policy.cord["pause_issue"])
    if why := stop_on_issue(github, policy, pause, set(), label=label, line=True):
        return f"The factory is paused: #{pause}: {why}."
    return None


def item_stop(
    github: GitHub, policy: Policy, number: int, issue: dict[str, Any] | None = None
) -> str | None:
    """Return why an issue or pull request is stopped, by its own label or comment."""
    issue = issue or github.get(f"/issues/{number}")
    names = {item["name"] for item in issue.get("labels", [])}
    return stop_on_issue(github, policy, number, names, label=policy.labels["stop"])


def stopped_above(
    github: GitHub,
    policy: Policy,
    pull: dict[str, Any],
    story_numbers: set[int],
    design: dict[str, Any] | None,
    feature: int | None,
) -> list[str]:
    """Return a problem for the pull request, and each story, design and feature above."""
    problems = []
    checks: list[tuple[str, int, dict[str, Any] | None]] = [
        ("This pull request", int(pull["number"]), pull)
    ]
    checks += [(f"Story #{n}", n, None) for n in sorted(story_numbers)]
    if design is not None:
        checks.append((f"Design #{design['number']}", int(design["number"]), design))
    if feature is not None:
        checks.append((f"Feature #{feature}", feature, None))
    for name, number, issue in checks:
        # A story or design is also stopped by anything above it, even a feature the
        # gate couldn't name.
        found = issue or github.get(f"/issues/{number}")
        if why := stop_with_parents(github, policy, found):
            problems.append(
                f"{name} is stopped: {why}. Only a `{RESUME_COMMAND}` comment from "
                f"@{policy.owner} on it restarts it. Nothing under it can merge."
            )
    return problems


def _resumed_at(github: GitHub, policy: Policy, number: int) -> str | None:
    return owner_commands(github, policy, number)[1]


def failed_jobs(github: GitHub, sha: str) -> set[str] | None:
    """Return the CI jobs that failed on a commit, or None if CI hasn't finished."""
    runs = github.get(
        f"/actions/workflows/{CI_WORKFLOW}/runs"
        f"?event=pull_request&head_sha={sha}&per_page=100"
    )["workflow_runs"]
    runs = [
        run
        for run in runs
        if run["head_sha"] == sha
        and (run["head_repository"] or {}).get("full_name") == github.repo
    ]
    if not runs:
        return None
    newest = max(runs, key=lambda run: run["id"])
    if newest["status"] != "completed":
        return None
    jobs = github.get(f"/actions/runs/{newest['id']}/jobs?filter=latest&per_page=100")
    return {
        job["name"]
        for job in jobs["jobs"]
        if job["conclusion"] in ("failure", "timed_out")
        and job["name"] not in IGNORED_JOBS
    }


def check_failures(github: GitHub, policy: Policy, pull: dict[str, Any]) -> list[str]:
    """Return automatic stops from CI: a check that keeps failing, or a reference mismatch.

    A check that fails on the commit and on each of `fix_rounds` commits before it has
    failed after that many fix rounds. Commits from before the owner's last
    `/factory-resume` on the pull request don't count.
    """
    number = int(pull["number"])
    resumed = _resumed_at(github, policy, number)
    commits = github.get_all(f"/pulls/{number}/commits")[-LOOK_BACK:]
    rounds: list[set[str]] = []
    for commit in reversed(commits):
        if resumed and commit["commit"]["committer"]["date"] <= resumed:
            break
        failed = failed_jobs(github, commit["sha"])
        if failed is not None:
            rounds.append(failed)
    if not rounds:
        return []

    problems = []
    needed = int(policy.cord["fix_rounds"]) + 1
    for name in sorted(rounds[0]):
        streak = 0
        for failed in rounds:
            if name not in failed:
                break
            streak += 1
        if streak >= needed:
            problems.append(
                f"Automatic stop: the CI job {name} failed on the newest {streak} "
                f"commits, after {needed - 1} fix rounds. Ask @{policy.owner} how to "
                "go on. A `/factory-resume` comment on this pull request starts the "
                "count again."
            )
    for name in sorted(set(policy.cord["reference_checks"]) & rounds[0]):
        problems.append(
            f"Automatic stop: the CI job {name}, which holds the reference examples, "
            "failed. Don't change an example to make it pass. Ask the owner."
        )
    return problems


def tier_problem(policy: Policy, tier: int | None, names_design: bool) -> list[str]:
    """Return a problem if a story reaches a tier that no feature allows."""
    if names_design and tier == 3:
        return [
            "Automatic stop: this names a design but changes Tier 3 (factory) files, "
            + "which no approved feature allows. Move them to their own pull request."
        ]
    return []


def revert_stop(github: GitHub, policy: Policy) -> str | None:
    """Return why a recent revert on main stops the line, unless the owner resumed."""
    pause = int(policy.cord["pause_issue"])
    resumed = _resumed_at(github, policy, pause)
    window = int(policy.cord["revert_window"])
    newest = github.request(
        "GET", f"/repos/{github.repo}/commits?sha=main&per_page={window}"
    )
    for commit in newest[:window]:
        message = commit["commit"]["message"]
        if not message.startswith("Revert"):
            continue
        if resumed and commit["commit"]["committer"]["date"] <= resumed:
            continue
        return (
            f"A revert is among the newest {window} commits on main "
            f"({commit['sha'][:7]}). Comment `{RESUME_COMMAND}` on #{pause} once the "
            "cause is dealt with."
        )
    return None


def missing_reports(github: GitHub, policy: Policy) -> list[str]:
    """Return stopped items that have no stop report within the allowed minutes.

    An item is found by its `factory:stop` label, so the owner should label an item that
    they stop by comment. The pause issue is always checked.
    """
    limit = timedelta(minutes=int(policy.cord["report_minutes"]))
    now = datetime.now(UTC)
    stop_label, pause_label = policy.labels["stop"], policy.labels["paused"]
    pause = int(policy.cord["pause_issue"])
    # Each is the issue's number, the label that counts, and whether it's the line.
    items: dict[int, tuple[str, bool]] = {pause: (pause_label, True)}
    for issue in github.get_all(f"/issues?state=open&labels={stop_label}"):
        items[int(issue["number"])] = (stop_label, False)
    for issue in github.get_all(f"/issues?state=all&labels={pause_label}"):
        items[int(issue["number"])] = (pause_label, True)

    found = []
    for number, (label, line) in sorted(items.items()):
        if not stop_on_issue(github, policy, number, {label}, label=label, line=line):
            continue
        comment_stop, _ = owner_commands(github, policy, number)
        times = [
            owner_label_time(github, policy, number, label),
            comment_stop[0] if comment_stop else None,
        ]
        since = max((time for time in times if time), default=None)
        if since is None:
            continue
        reported = any(
            _first_line(comment["body"]).startswith(STOP_REPORT)
            and comment["created_at"] >= since
            for comment in github.get_all(f"/issues/{number}/comments")
        )
        started = datetime.fromisoformat(since)
        if not reported and now - started > limit:
            found.append(f"#{number} was stopped at {since} and has no stop report.")
    return found


def stop_with_parents(
    github: GitHub, policy: Policy, issue: dict[str, Any]
) -> str | None:
    """Return why an issue is stopped, by itself or by an issue it's a sub-issue of."""
    number = int(issue["number"])
    if "pull_request" in issue or "head" in issue:
        # GitHub has no parent to read for a pull request.
        return item_stop(github, policy, number, issue)
    current: dict[str, Any] | None = issue
    for _ in range(5):
        if why := item_stop(github, policy, number, current):
            return f"#{number}: {why}"
        parent = github.parent_of(number)
        if parent is None:
            return None
        number = int(parent["number"])
        current = None
    return None
