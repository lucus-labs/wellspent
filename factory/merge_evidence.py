"""Read what CI, QA and the author said about one exact commit.

Each function returns why the evidence isn't enough, or None if it is. Comments and
descriptions are untrusted text: they're compared, never executed.
"""

import re
from typing import Any

from factory.github import GitHub, GitHubError
from factory.policy import Policy, same_login
from factory.stories import visible

CI_WORKFLOW = "ci.yml"
CI_PATH = f".github/workflows/{CI_WORKFLOW}"
# These jobs in ci.yml are skipped when `main` changes.
PULL_REQUEST_ONLY = {"Clean-clone build", "Dependency review"}

QA_PASSED = "/qa-passed"
QA_FAILED = "/qa-failed"
NOTHING_PLANNED = "nothing planned"
IMAGE = re.compile(
    r"!\[[^\[\]\n]*\]\(https://[^\s)\[]+\)|<img\s[^<>]*\bsrc=\"https://[^\"]+\""
)

UX_NONE = "none of these"
UX_ANSWERS = {
    "wording about money",
    "navigation",
    "new required fields",
    "actions that delete or can't be undone",
    UX_NONE,
}


def _listed(answer: dict[str, Any], key: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = answer[key]
    if len(items) != answer["total_count"]:
        raise GitHubError(f"GitHub didn't list all of the {key.replace('_', ' ')}.")
    return items


def ci_problem(
    github: GitHub, policy: Policy, commit: str, branch: str, event: str
) -> str | None:
    """Return why the newest CI run for a commit doesn't count as passed."""
    answer = github.get(
        f"/actions/workflows/{CI_WORKFLOW}/runs"
        f"?event={event}&head_sha={commit}&per_page=100"
    )
    runs = [
        run
        for run in _listed(answer, "workflow_runs")
        if run["path"] == CI_PATH
        and run["event"] == event
        and run["head_sha"] == commit
        and run["head_branch"] == branch
        and (run["head_repository"] or {}).get("full_name") == github.repo
    ]
    if not runs:
        return "CI hasn't run"
    newest = max(runs, key=lambda run: run["id"])
    if newest["status"] != "completed":
        return "CI hasn't finished"
    if newest["conclusion"] != "success":
        return "CI didn't pass"

    answer = github.get(f"/actions/runs/{newest['id']}/jobs?filter=latest&per_page=100")
    jobs = _listed(answer, "jobs")
    for name in policy.required_checks:
        results = [job["conclusion"] for job in jobs if job["name"] == name]
        skipped = event == "push" and name in PULL_REQUEST_ONLY
        if results != ["success"] and not (skipped and results == ["skipped"]):
            return f"the CI job {name} doesn't have exactly one pass"
    return None


def _qa_comment(
    github: GitHub, policy: Policy, number: int, commit: str
) -> dict[str, Any] | None:
    """Return the owner's newest QA pass for a commit, or a newer fail."""
    newest = None
    for comment in github.get_all(f"/issues/{number}/comments"):
        words = (comment["body"] or "").split(maxsplit=2)[:2]
        if same_login(comment["user"], policy.owner) and (
            words == [QA_PASSED, commit] or words[:1] == [QA_FAILED]
        ):
            newest = comment
    return newest


def _read_report(lines: list[str]) -> dict[str, list[str]] | None:
    """Read the "Name: result" lines. Everything after Screenshots belongs to it."""
    found: dict[str, list[str]] = {}
    for position, line in enumerate(lines):
        name, colon, result = line.partition(":")
        if not colon or not re.fullmatch(r"[A-Za-z][\w /(),-]*", name):
            return None
        if name.lower() == "screenshots":
            found["screenshots"] = ["\n".join([result, *lines[position + 1 :]]).strip()]
            break
        found.setdefault(name.lower(), []).append(result.strip())
    return found


def _screenshots_problem(policy: Policy, paths: list[str], shown: str) -> str | None:
    web = [p for p in paths if p.startswith("src/web/") and not policy.is_test(p)]
    if not web or IMAGE.search(shown):
        return None
    if any(path.endswith((".vue", ".css")) for path in web):
        return "its QA report has no screenshots"
    if not re.match(r"nothing visible changed\b", shown, re.IGNORECASE):
        return "its QA report doesn't say whether anything visible changed"
    return None


def qa_problem(
    github: GitHub,
    policy: Policy,
    number: int,
    commit: str,
    *,
    builds: str,
    paths: list[str],
) -> str | None:
    """Return why there's no complete QA report that this exact commit passed."""
    comment = _qa_comment(github, policy, number, commit)
    if comment is None:
        return "there's no QA report for its newest commit"
    if (
        comment["created_at"] != comment["updated_at"]
        # Those times are whole seconds, so also ask whether it was ever edited.
        or github.comment_last_edited(comment["node_id"]) is not None
    ):
        return "its QA report was edited, so it needs a new one"
    if (comment["body"] or "").split()[0] == QA_FAILED:
        return "QA didn't pass it"
    first, *lines = [
        line.strip() for line in comment["body"].splitlines() if line.strip()
    ]
    readable = first == f"{QA_PASSED} {commit}" and "<!--" not in comment["body"]
    report = _read_report(lines) if readable else None
    if report is None:
        return "its QA report can't be read"
    if report.pop("builds", None) != [builds]:
        return f"its QA report doesn't say `Builds: {builds}`"
    if report.pop("reviewer", None) not in (["passed"], ["passed."]):
        return "its QA report doesn't say `Reviewer: passed`"
    security = report.pop("security reviewer", [])
    if len(security) != 1 or not re.fullmatch(
        r"passed\.?|not needed\. \S.*", security[0]
    ):
        return "its QA report doesn't say what the security reviewer decided"
    shown = report.pop("screenshots", [""])[0]
    if problem := _screenshots_problem(policy, paths, shown):
        return problem
    results = [result for found in report.values() for result in found]
    person = [r for r in results if re.match(r"still for a person\. \S", r)]
    if not any(re.match(r"passed\. \S", r) for r in results) or any(
        r not in person and not re.match(r"passed\. \S", r) for r in results
    ):
        return "its QA report doesn't show that everything it checked passed"
    if person:
        return "its QA report leaves something for a person to check"
    return None


def ux_problem(body: str | None) -> str | None:
    """Return why the author's UX answer means the owner looks first."""
    text = visible(body).replace("\r\n", "\n")
    sections = re.findall(
        r"^## UX review[ \t]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL
    )
    if len(sections) != 1:
        return "its description needs one UX review section"
    boxes = re.findall(r"^[ \t]*[-*] \[([ xX])\] (.+)$", sections[0], re.MULTILINE)
    answers = {label.strip().lower(): mark != " " for mark, label in boxes}
    if answers.keys() != UX_ANSWERS or len(boxes) != len(UX_ANSWERS):
        return "its UX review doesn't match the template"
    ticked = {label for label, chosen in answers.items() if chosen}
    if not ticked:
        return "its UX review isn't answered"
    if ticked != {UX_NONE}:
        return "its UX review says a person checks the screens"
    return None
