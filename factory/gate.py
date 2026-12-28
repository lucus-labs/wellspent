"""Decide whether a pull request has the approval its changes need.

Runs from main and reads everything it judges from the GitHub API. Text from the
pull request and its issues is untrusted: it is compared, never executed.
"""

import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from factory.app import Result, sign_in, sign_out
from factory.approved_text import Unclear, feature_of, folders_of
from factory.github import GitHub, GitHubError
from factory.policy import NEVER, Change, Policy, is_under, same_login
from factory.stories import closing_problem, numbers_after, story_problems

GUIDE = "factory/README.md"
BASE = "main"
APPROVE_COMMAND = "/factory-approve"
TIER_NAMES = {
    0: "Tier 0 (open)",
    1: "Tier 1 (standard)",
    2: "Tier 2 (guarded)",
    3: "Tier 3 (owner)",
    NEVER: "Never allowed",
}


class Rejected(Exception):
    """The pull request can't be judged at all, for example because it's a fork."""


class NotApproved(Exception):
    """The owner's approval of an issue is missing or no longer stands."""


@dataclass
class Report:
    tier: int | None = None
    files: list[tuple[int, Change]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    areas: list[dict[str, Any]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.tier is not None and not self.problems


def design_numbers(body: str | None) -> set[int]:
    """Return the issues named on "Design: #12" lines, ignoring hidden comments."""
    return numbers_after("design:", body)


# Temporary, with plan_approval_problem below. The gate doesn't accept plans any more,
# but the goals-and-slices skill and its tests use these until they're replaced.
PLAN_LABEL = "factory:plan-approved"


def plan_numbers(body: str | None) -> set[int]:
    return numbers_after("plan:", body)


def files_at(github: GitHub, commit: str) -> dict[str, tuple[str, str]]:
    """Return the mode and content hash of every file in a commit."""
    tree = github.get(f"/git/trees/{commit}?recursive=1")
    if tree["truncated"] is not False:
        raise GitHubError(f"GitHub didn't list every file in commit {commit}.")
    items = [item for item in tree["tree"] if item["type"] != "tree"]
    files = {item["path"]: (item["mode"], item["sha"]) for item in items}
    if len(files) != len(items):
        raise GitHubError(f"GitHub listed a file twice in commit {commit}.")
    return files


def main_sha(github: GitHub) -> str:
    sha: str = github.get(f"/git/ref/heads/{BASE}")["object"]["sha"]
    return sha


def read_changes(github: GitHub, head_sha: str) -> list[Change]:
    """List what a commit changes since it left main. A move is two changes.

    The result counts for one commit, so compare that commit's files directly. Commit
    hashes always give the same answer, and an incomplete list is an error.
    """
    compared = github.get(f"/compare/{main_sha(github)}...{head_sha}?per_page=1")
    before = files_at(github, compared["merge_base_commit"]["sha"])
    after = files_at(github, head_sha)
    changes = []
    for path in sorted(before.keys() | after.keys()):
        if path not in before:
            changes.append(Change(path, "added"))
        elif path not in after:
            changes.append(Change(path, "removed"))
        elif before[path] != after[path]:
            changes.append(Change(path, "modified"))
    return changes


def read_pull_request(
    github: GitHub, number: int, head_sha: str, wait: float
) -> tuple[dict[str, Any], list[Change]]:
    """Read the pull request and everything one exact commit changes."""
    for attempt in range(3):
        if attempt:
            time.sleep(wait)
        pull = github.get(f"/pulls/{number}")
        head_repo = pull["head"]["repo"]
        if head_repo is None or head_repo["full_name"] != github.repo:
            raise Rejected(
                "This comes from a fork. Only branches in this repository can merge."
            )
        if pull["base"]["ref"] != BASE:
            raise Rejected(f"This doesn't merge into {BASE}, so it can't be checked.")
        if pull["head"]["sha"] != head_sha:
            continue
        changes = read_changes(github, head_sha)
        if not changes:
            raise Rejected("The pull request doesn't change any files.")
        return pull, changes
    raise Rejected("The pull request has a newer commit than the one being checked.")


def owner_labeled_at(
    github: GitHub, policy: Policy, number: int, label: str
) -> str | None:
    """Return when the owner added a label, unless something since then voids it."""
    labeled_at = None
    for event in github.get_all(f"/issues/{number}/events"):
        if event["event"] == "labeled" and event["label"]["name"] == label:
            by_owner = same_login(event["actor"], policy.owner)
            labeled_at = event["created_at"] if by_owner else None
        elif event["event"] in ("renamed", "closed", "reopened"):
            labeled_at = None
    return labeled_at


def approval(
    github: GitHub, policy: Policy, issue: dict[str, Any], kind: str, label: str
) -> tuple[str, str | None]:
    """Return when the owner approved an issue, and when it was last edited.

    Read the issue's text before calling this, so a later edit can't go unnoticed.
    """
    number = issue["number"]
    if "pull_request" in issue:
        raise NotApproved(f"#{number} is a pull request, not a {kind} issue.")
    if issue["state"] != "open":
        raise NotApproved(
            f"{kind.capitalize()} #{number} is closed. Link the current {kind} instead."
        )
    if label not in {item["name"] for item in issue["labels"]}:
        raise NotApproved(
            f"{kind.capitalize()} #{number} doesn't have the `{label}` label yet."
        )

    approved_at = owner_labeled_at(github, policy, number, label)
    if approved_at is None:
        raise NotApproved(
            f"The approval on {kind} #{number} doesn't count: someone other than "
            f"@{policy.owner} added the label, or the {kind} was renamed, closed or "
            f"reopened afterwards. Remove and reapply `{label}`."
        )

    edited_at = github.issue_last_edited(number)
    # Both times come from GitHub in the same format. They're whole seconds, so an
    # edit in the same second as the label counts as after it.
    if edited_at is not None and edited_at >= approved_at:
        raise NotApproved(
            f"{kind.capitalize()} #{number} was edited after it was approved. "
            f"Read it again, then remove and reapply `{label}`."
        )
    return approved_at, edited_at


def plan_approval_problem(
    github: GitHub, policy: Policy, plan: dict[str, Any]
) -> str | None:
    """Temporary: see PLAN_LABEL."""
    try:
        approval(github, policy, plan, "plan", PLAN_LABEL)
    except NotApproved as error:
        return str(error)
    return None


def check_approval(
    github: GitHub, policy: Policy, issue: dict[str, Any], kind: str, report: Report
) -> str:
    """Return when the owner approved a design or feature that they also filed."""
    number = issue["number"]
    if not same_login(issue["user"], policy.owner):
        raise NotApproved(
            f"{kind.capitalize()} #{number} wasn't filed from @{policy.owner}'s "
            "account. The owner needs to file their own."
        )
    label = policy.labels[f"{kind}_approved"]
    approved_at, edited_at = approval(github, policy, issue, kind, label)
    edited = f"last edited {edited_at}" if edited_at else "never edited"
    report.notes.append(
        f"{kind.capitalize()} #{number}: approved {approved_at}, {edited}."
    )
    return approved_at


def check_feature(
    github: GitHub,
    policy: Policy,
    number: int,
    design: dict[str, Any],
    design_approved_at: str,
    report: Report,
) -> None:
    feature = github.get(f"/issues/{number}")
    approved_at = check_approval(github, policy, feature, "feature", report)
    # Whole seconds again, so the same second doesn't show which came first.
    if approved_at >= design_approved_at:
        raise NotApproved(
            f"Feature #{number} wasn't approved before design #{design['number']}. "
            "Check that the design still fits the feature, then remove and reapply "
            f"`{policy.labels['design_approved']}` on the design."
        )
    designs = github.get_all(f"/issues/{number}/sub_issues")
    # A linked issue can be in another repository, so its number isn't enough.
    if design["id"] not in {item["id"] for item in designs}:
        raise NotApproved(
            f"Design #{design['number']} names feature #{number}, but isn't a "
            "sub-issue of it. Link them on GitHub."
        )


def active_design_problem(
    github: GitHub, policy: Policy, number: int, *, has_feature: bool
) -> str | None:
    """Return why a design can't be used with the others that are open and approved."""
    label = policy.labels["design_approved"]
    same = []
    for issue in github.get_all(f"/issues?state=open&labels={label}"):
        if "pull_request" in issue:
            continue
        try:
            is_same = (feature_of(issue) is not None) == has_feature
        except Unclear:
            # It might be the same kind, so it counts.
            is_same = True
        if is_same:
            same.append(issue["number"])
    if number not in same:
        raise GitHubError(f"GitHub's list of approved designs doesn't match #{number}.")
    if same == [number]:
        return None
    return (
        f"Only one approved design {'with' if has_feature else 'without'} a feature "
        "can be open at a time. Open now: "
        f"{', '.join(f'#{item}' for item in sorted(same))}. Close the others or remove "
        f"their `{label}` label."
    )


def check_design(
    github: GitHub,
    policy: Policy,
    pull: dict[str, Any],
    report: Report,
    wait: float,
) -> None:
    numbers = design_numbers(pull["body"])
    if len(numbers) != 1:
        found = "no design" if not numbers else f"{len(numbers)} designs"
        report.problems.append(
            f"This needs one approved design, and it links {found}. Put it on its own "
            "line in the description, like `Design: #12`."
        )
        return

    number = numbers.pop()
    design = github.get(f"/issues/{number}")
    try:
        approved_at = check_approval(github, policy, design, "design", report)
        feature = feature_of(design)
        folders = folders_of(design)
        if feature is not None:
            check_feature(github, policy, feature, design, approved_at, report)
    except NotApproved as error:
        report.problems.append(str(error))
        return
    except Unclear as error:
        report.problems.append(
            f"Design #{number} {error}. Have the owner fix it and approve it again."
        )
        return

    if problem := active_design_problem(
        github, policy, number, has_feature=feature is not None
    ):
        report.problems.append(problem)
        return
    report.notes.append(f"Design #{number} covers: {quote_paths(folders)}")

    commits = github.commit_texts(main_sha(github), pull["head"]["sha"])
    if feature is not None:
        report.problems += story_problems(github, policy, number, pull, commits, wait)
    elif problem := closing_problem(
        github, pull, number, commits, wait, must_close=False
    ):
        report.problems.append(problem)

    outside = [
        path
        for tier, change in report.files
        if tier == 2
        for path in (change.path, change.old_path)
        if path is not None
        and not policy.is_open(path)
        and not any(is_under(path, item) for item in folders)
    ]
    if outside:
        report.problems.append(
            f"These guarded files aren't in a folder that design #{number} lists: "
            f"{quote_paths(outside)}. Move them out of this pull request, or have the "
            "owner add them to its Folders and approve it again."
        )


def check_owner_approval(
    github: GitHub, policy: Policy, pull: dict[str, Any], report: Report
) -> None:
    others = [change.path for tier, change in report.files if tier != 3]
    if others:
        report.problems.append(
            "Factory changes need their own pull request. Move these out: "
            f"{quote_paths(others)}"
        )

    line = f"{APPROVE_COMMAND} {pull['head']['sha']}"
    for comment in github.get_all(f"/issues/{pull['number']}/comments"):
        if (
            comment["body"].strip() == line
            and same_login(comment["user"], policy.owner)
            and comment["created_at"] == comment["updated_at"]
            # Those times are whole seconds, so also ask whether it was ever edited.
            and github.comment_last_edited(comment["node_id"]) is None
        ):
            report.notes.append(f"@{policy.owner} approved this exact commit.")
            return
    report.problems.append(
        f"Tier 3 needs @{policy.owner} to approve this exact commit. After reviewing "
        f"it, add a new comment with only this line: `{line}`"
    )


def check(
    github: GitHub, policy: Policy, number: int, head_sha: str, wait: float = 5
) -> Report:
    report = Report()
    try:
        pull, changes = read_pull_request(github, number, head_sha, wait)
    except Rejected as error:
        report.problems.append(str(error))
        return report

    report.files = [(policy.tier_of(change), change) for change in changes]
    report.tier = max(tier for tier, _ in report.files)
    paths = {
        path
        for _, change in report.files
        for path in (change.path, change.old_path)
        if path is not None
    }

    if report.tier == NEVER:
        blocked = [change.path for tier, change in report.files if tier == NEVER]
        report.problems.append(
            "These look like secrets, settings or personal data, which can never be "
            f"committed: {quote_paths(blocked)}"
        )
    elif report.tier == 3:
        check_owner_approval(github, policy, pull, report)
    elif report.tier == 2 or design_numbers(pull["body"]):
        report.areas = policy.areas_for(paths) if report.tier == 2 else []
        check_design(github, policy, pull, report, wait)
    return report


def safe(text: str) -> str:
    """Make a file name harmless in logs, Markdown and workflow commands."""
    return "".join(
        character
        if character.isascii() and (character.isalnum() or character in " ._/@+=,()-")
        else f"\\u{ord(character):04x}"
        for character in text
    )


def quote_paths(paths: list[str], limit: int = 20) -> str:
    shown = ", ".join(f"`{safe(path)}`" for path in paths[:limit])
    extra = len(paths) - limit
    return f"{shown} and {extra} more" if extra > 0 else shown


def render(report: Report) -> str:
    lines = [f"## Factory gate: {'passed' if report.passed else 'not yet'}", ""]
    if report.tier is not None:
        lines.append(f"This is **{TIER_NAMES[report.tier]}**.")
        deciding = [c.path for tier, c in report.files if tier == report.tier]
        lines += [f"Set by: {quote_paths(deciding)}", ""]
    if report.problems:
        lines += ["### To fix", "", *(f"- {item}" for item in report.problems), ""]
    if report.notes:
        lines += ["### Notes", "", *(f"- {item}" for item in report.notes), ""]
    for area in report.areas:
        lines += [f"### {area['name']}", ""]
        lines += [f"- Checked by CI: {item}" for item in area["checked_by_ci"]]
        lines += [f"- **Check yourself:** {item}" for item in area["checked_by_you"]]
        lines.append("")
    lines.append(f"The rules are in `{GUIDE}`.")
    return "\n".join(lines) + "\n"


def run_url() -> str:
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    run = os.environ.get("GITHUB_RUN_ID", "")
    return f"{server}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{run}"


def check_and_report(number: int, head_sha: str) -> Report:
    """Check a pull request, with the App's result blocking it until that's done."""
    github = GitHub.from_environment()
    app = sign_in(github.repo, github.api_url)
    try:
        result = Result(app, head_sha, run_url())
        try:
            report = check(github, Policy.load(), number, head_sha)
        except GitHubError as error:
            report = unfinished(error)
        result.finish(report.passed, render(report))
    finally:
        sign_out(app)
    return report


def unfinished(error: GitHubError) -> Report:
    return Report(problems=[f"Couldn't finish the check: {safe(str(error))}"])


def main() -> int:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text("utf-8"))
    pull = event["pull_request"]
    try:
        report = check_and_report(int(pull["number"]), str(pull["head"]["sha"]))
    except GitHubError as error:
        # The App couldn't report, so this job's own failure has to block the merge.
        report = unfinished(error)

    text = render(report)
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(text)
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
