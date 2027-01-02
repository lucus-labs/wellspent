"""Decide whether a pull request has the approval its changes need.

Runs from main and reads everything it judges from the GitHub API. Text from the
pull request and its issues is untrusted: it is compared, never executed.
"""

import json
import os
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from itertools import pairwise
from pathlib import Path
from typing import Any, NamedTuple

from factory import cord
from factory.app import Result, sign_in, sign_out
from factory.approved_text import Unclear, folders_of
from factory.github import GitHub, GitHubError
from factory.policy import NEVER, Change, Policy, is_under, same_login
from factory.stories import (
    feature_above,
    is_feature,
    numbers_after,
    open_designs,
    planned_work_closed,
    story_problems,
    visible,
)

GUIDE = "factory/README.md"
BASE = "main"
QUEUE_BRANCHES = "gh-readonly-queue/"
QUEUE_BRANCH = re.compile(
    rf"gh-readonly-queue/{BASE}/pr-([1-9][0-9]{{0,9}})-[0-9a-f]{{40}}"
)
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


class Outcome(Enum):
    """Why a pull request passed. Never merge OWNER_DECIDES for the owner."""

    OPEN = "no approval needed"
    STORY = "a story of an approved feature"
    OWNER_DECIDES = "no approved feature, so the owner decides by merging"
    OWNER_COMMIT = "the owner approved this commit"


class Approval(NamedTuple):
    """When the owner added a label. Its event's ID settles which came first."""

    at: str
    event: int


@dataclass
class Report:
    tier: int | None = None
    # What the pull request was checked as. Read outcome instead, which needs a pass.
    checked_as: Outcome | None = None
    files: list[tuple[int, Change]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    areas: list[dict[str, Any]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.checked_as is not None and not self.problems

    @property
    def outcome(self) -> Outcome | None:
        return self.checked_as if self.passed else None

    @property
    def title(self) -> str:
        return f"Passed: {self.outcome.value}" if self.outcome else "Not yet"


def design_numbers(body: str | None) -> set[int]:
    """Return the issues named on "Design: #12" lines, ignoring hidden comments."""
    return numbers_after("design:", body)


def seems_to_name_design(body: str | None) -> bool:
    """Return whether a line starts with "Design" and gives a number we can't read.

    Such as "Design: 12", "**Design:** #12", or "## Design" with "#12" below it. Without
    this, a typo would look the same as having no design.
    """
    if design_numbers(body):
        return False
    tag = r"</?[a-z][a-z0-9]*(\s[^<>]*)?>"
    text = re.sub(tag, "", visible(body), flags=re.IGNORECASE).lower()
    lines = [line for line in text.splitlines() if line.strip()]
    for line, below in pairwise([*lines, ""]):
        # A list number, a ticked box or "Approved" can come first.
        start = re.match(r"(?:[\W\d_]|x\]|approved\b)*designs?(?![^\W_])", line)
        if start and (
            re.match(r"[\W_]*(#|((issue|number|no|gh)[\W_]*)?\d)", line[start.end() :])
            or re.search(r"#\d|/issues/\d", line[start.end() :])
            or re.match(r"[\W_]*(#\d|\d+[\W_]*$|https?://\S+/issues/\d)", below)
        ):
            return True
    return False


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


def changes_between(github: GitHub, old_sha: str, new_sha: str) -> list[Change]:
    """List how two commits' files differ. A move is two changes."""
    before, after = files_at(github, old_sha), files_at(github, new_sha)
    changes = []
    for path in sorted(before.keys() | after.keys()):
        if path not in before:
            changes.append(Change(path, "added"))
        elif path not in after:
            changes.append(Change(path, "removed"))
        elif before[path] != after[path]:
            changes.append(Change(path, "modified"))
    return changes


def read_changes(github: GitHub, head_sha: str) -> list[Change]:
    """List what a commit changes since it left main.

    The result counts for one commit, so compare that commit's files directly. Commit
    hashes always give the same answer, and an incomplete list is an error.
    """
    compared = github.get(f"/compare/{main_sha(github)}...{head_sha}?per_page=1")
    return changes_between(github, compared["merge_base_commit"]["sha"], head_sha)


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
    github: GitHub,
    policy: Policy,
    number: int,
    label: str,
    *,
    or_org: bool = False,
) -> Approval | None:
    """Return when the owner added a label, unless something since then voids it.

    The Actions token isn't a member of the organization, so it can see the organization
    as who added a label. `or_org` accepts that too, as the lock check does.
    """
    labeled_at = None
    repo_owner = github.repo.split("/")[0]
    for event in github.get_all(f"/issues/{number}/events"):
        if event["event"] == "labeled" and event["label"]["name"] == label:
            by_owner = same_login(event["actor"], policy.owner) or (
                or_org and same_login(event["actor"], repo_owner)
            )
            added = Approval(event["created_at"], event["id"])
            labeled_at = added if by_owner else None
        elif event["event"] in ("renamed", "closed", "reopened"):
            labeled_at = None
    return labeled_at


def approval(
    github: GitHub,
    policy: Policy,
    issue: dict[str, Any],
    kind: str,
    label: str,
    *,
    or_org: bool = False,
) -> tuple[Approval, str | None]:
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

    approved = owner_labeled_at(github, policy, number, label, or_org=or_org)
    if approved is None:
        raise NotApproved(
            f"The approval on {kind} #{number} doesn't count: someone other than "
            f"@{policy.owner} added the label, or the {kind} was renamed, closed or "
            f"reopened afterwards. Remove and reapply `{label}`."
        )

    edited_at = github.issue_last_edited(number)
    # Both times come from GitHub in the same format. They're whole seconds, so an
    # edit in the same second as the label counts as after it.
    if edited_at is not None and edited_at >= approved.at:
        raise NotApproved(
            f"{kind.capitalize()} #{number} was edited after it was approved. "
            f"Read it again, then remove and reapply `{label}`."
        )
    return approved, edited_at


def check_approval(
    github: GitHub, policy: Policy, issue: dict[str, Any], kind: str, report: Report
) -> Approval:
    """Return when the owner approved an issue that they also filed."""
    number = issue["number"]
    if not same_login(issue["user"], policy.owner):
        raise NotApproved(
            f"{kind.capitalize()} #{number} wasn't filed from @{policy.owner}'s "
            "account. The owner needs to file their own."
        )
    label = policy.labels[f"{kind}_approved"]
    approved, edited_at = approval(github, policy, issue, kind, label)
    edited = f"last edited {edited_at}" if edited_at else "never edited"
    report.notes.append(
        f"{kind.capitalize()} #{number}: approved {approved.at}, {edited}."
    )
    return approved


def check_design_issue(
    github: GitHub, policy: Policy, design: dict[str, Any], report: Report
) -> None:
    """Check that a design is open and that the owner filed it. It needs no approval."""
    number = design["number"]
    if "pull_request" in design:
        raise NotApproved(f"#{number} is a pull request, not a design issue.")
    if design["state"] != "open":
        raise NotApproved(f"Design #{number} is closed. Link the current design.")
    if not same_login(design["user"], policy.owner):
        raise NotApproved(
            f"Design #{number} wasn't filed from @{policy.owner}'s account. The owner "
            "needs to file their own."
        )
    report.notes.append(f"Design #{number}: open, and filed by @{policy.owner}.")


def check_feature(
    github: GitHub,
    policy: Policy,
    number: int,
    design: dict[str, Any],
    _design_approved_at: Any,
    report: Report,
) -> None:
    # The gate passes None. The designs-and-stories script still passes a design's
    # approval time until it stops asking for one, and keeps the old ordering check.
    feature = github.get(f"/issues/{number}")
    approved = check_approval(github, policy, feature, "feature", report)
    if _design_approved_at is not None and approved >= _design_approved_at:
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


def shared_paths(some: list[str], others: list[str]) -> list[str]:
    """Return what two lists both cover.

    When one folder is inside another, the inner one is what they share.
    """
    return sorted(
        {a for a in some for b in others if is_under(a, b)}
        | {b for a in some for b in others if is_under(b, a)}
    )


def locked_story_folders(
    github: GitHub, policy: Policy, story: int
) -> tuple[list[str], str | None]:
    """Return the folders a story listed when it was locked, or why they can't be used.

    The owner files a story and locks it, and only the owner's lock counts. Its Folders are what the owner
    could see then, so an edit after the lock voids them. The design's Folders can be
    edited at any time, so they never say what a story may change.
    """
    issue = github.get(f"/issues/{story}")
    # The Actions token isn't a member of the organization, so GitHub shows it the
    # organization, not the person, as who locked. A lock by someone else with write
    # access looks the same, so the check that the owner filed the story matters.
    repo_owner = github.repo.split("/")[0]
    locked = None
    for event in github.get_all(f"/issues/{story}/events"):
        if event["event"] == "locked":
            by_owner = same_login(event["actor"], policy.owner) or same_login(
                event["actor"], repo_owner
            )
            locked = event["created_at"] if by_owner else None
        elif event["event"] == "unlocked":
            locked = None
    if issue["locked"] is not True or locked is None:
        return [], (
            f"Story #{story} isn't locked by @{policy.owner}. Ask the owner to check "
            "it and lock it."
        )
    edited = github.issue_last_edited(story)
    # Both times are whole seconds, so an edit in the same second counts as after.
    if edited is not None and edited >= locked:
        return [], (
            f"Story #{story} was edited after it was locked, so its Folders can't be "
            "trusted. Read it again, then unlock and lock it."
        )
    try:
        return folders_of(issue), None
    except Unclear as error:
        return [], f"Story #{story} {error}. Have the owner fix it and check again."


def story_notes(
    number: int, folders: list[str], story: int, listed: list[str]
) -> list[str]:
    """Return notes that show how a story's Folders sit inside its design's.

    These only help the reader, so nothing here can fail the check.
    """
    own = shared_paths(folders, listed)
    rest = [
        path for path in folders if not any(is_under(path, item) for item in listed)
    ]
    covers = quote_paths(own) if own else "nothing"
    notes = [f"Story #{story} covers, from design #{number}: {covers}"]
    if rest:
        notes.append(
            f"Design #{number} also covers these, which story #{story} doesn't list in "
            f"full: {quote_paths(rest)}"
        )
    return notes


def overlap_notes(
    github: GitHub, policy: Policy, number: int, folders: list[str]
) -> list[str]:
    """Return a note for each other open design that may change the same paths.

    These only help the reader, so nothing here can fail the check.
    """
    try:
        designs = open_designs(github, policy)
    except GitHubError:
        return ["Couldn't check whether other open designs list the same paths."]
    notes = []
    for design in designs:
        other = design["number"]
        if other == number:
            continue
        try:
            theirs = folders_of(design)
        except (Unclear, GitHubError):
            notes.append(
                f"Couldn't read the Folders of open design #{other}, so check whether "
                "it changes the same paths."
            )
            continue
        if shared := shared_paths(folders, theirs):
            notes.append(
                f"Open design #{other} also covers {quote_paths(shared)}. "
                "Check that their changes work together."
            )
    return notes


def check_design(
    github: GitHub,
    policy: Policy,
    pull: dict[str, Any],
    report: Report,
    wait: float,
) -> None:
    numbers = design_numbers(pull["body"])
    if len(numbers) != 1:
        report.problems.append(
            f"This can have only one design, and it links {len(numbers)} designs. Keep "
            "one line in the description, like `Design: #12`."
        )
        return

    number = numbers.pop()
    design = github.get(f"/issues/{number}")
    # A new feature has no design, so the line names the feature, and its stories are
    # its sub-issues. Its folders are the story's own, read after the lock.
    own_parent = is_feature(policy, design) and "pull_request" not in design
    try:
        if own_parent:
            feature: int | None = number
            folders: list[str] = []
            check_approval(github, policy, design, "feature", report)
            report.notes.append(
                f"Feature #{number} has no design, so its stories sit under it."
            )
        else:
            check_design_issue(github, policy, design, report)
            feature = feature_above(policy, design)
            folders = folders_of(design)
        if feature is None:
            raise NotApproved(
                f"Design #{number} doesn't name a feature. A design is authorized by "
                f"the feature @{policy.owner} approved, so it needs one. Work with no "
                "feature has no design: remove the `Design:` line and the owner "
                "decides by merging."
            )
        if not own_parent:
            check_feature(github, policy, feature, design, None, report)
    except NotApproved as error:
        report.problems.append(str(error))
        return
    except Unclear as error:
        report.problems.append(
            f"Design #{number} {error}. Have the owner fix it and check again."
        )
        return

    report.checked_as = Outcome.STORY
    guarded = [
        path
        for tier, change in report.files
        if tier == 2
        for path in (change.path, change.old_path)
        if path is not None and not policy.is_open(path)
    ]
    covers = [f"Design #{number} covers: {quote_paths(folders)}"]
    commits = github.commit_texts(main_sha(github), pull["head"]["sha"])
    problems = story_problems(github, policy, number, pull, commits, wait)
    report.problems += problems
    if problems:
        report.notes += covers + overlap_notes(github, policy, number, folders)
        return

    story = min(numbers_after("closes", pull["body"]))
    listed, why = locked_story_folders(github, policy, story)
    if why:
        report.problems.append(why)
        report.notes += covers
    else:
        report.notes += story_notes(number, folders, story, listed)
    report.notes += overlap_notes(github, policy, number, folders)

    outside = [
        path for path in guarded if not any(is_under(path, item) for item in listed)
    ]
    if outside and not why:
        report.problems.append(
            f"Automatic stop: these guarded files aren't in a folder that story "
            f"#{story} listed when it was locked: {quote_paths(outside)}. Move them "
            "out of this pull request, or have the owner file a story that lists them."
        )


def check_without_design(
    github: GitHub,
    policy: Policy,
    pull: dict[str, Any],
    report: Report,
    wait: float,
) -> None:
    """Accept work with no design, unless it's work that should have one."""
    guarded = report.tier == 2
    report.checked_as = Outcome.OWNER_DECIDES if guarded else Outcome.OPEN
    if guarded and seems_to_name_design(pull["body"]):
        report.problems.append(
            "The description seems to name a design, but the gate can't read it. Put it "
            "on its own line, like `Design: #12`. If this has no design, reword the "
            'line that starts with "Design".'
        )
        return

    commits = github.commit_texts(main_sha(github), pull["head"]["sha"])
    if planned := planned_work_closed(github, policy, pull, commits, wait):
        report.problems.append(
            f"This has no design, and merging it would close {', '.join(planned)}. "
            "Work on those needs an approved feature and its design. Put it on its own line in the "
            "description, like `Design: #12`. If this isn't that work, stop it closing "
            "them: check the branch name, the title, the description, every commit "
            "message, and the issues linked in the sidebar."
        )
    elif guarded:
        report.notes.append(
            "**No approved feature covers this.** It changes guarded files, so "
            f"@{policy.owner} is deciding on it by merging it."
        )


def check_owner_approval(
    github: GitHub, policy: Policy, pull: dict[str, Any], report: Report
) -> None:
    report.checked_as = Outcome.OWNER_COMMIT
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


def cord_problems(
    github: GitHub, policy: Policy, pull: dict[str, Any], report: Report
) -> list[str]:
    """Return why a stopped line, a stopped item above this, or an automatic stop fails it."""
    problems = []
    if why := cord.line_stop(github, policy):
        problems.append(f"{why} Nothing can merge until @{policy.owner} resumes it.")
    designs = design_numbers(pull["body"])
    design = feature = None
    if len(designs) == 1:
        design = github.get(f"/issues/{min(designs)}")
        try:
            feature = feature_above(policy, design)
        except Unclear:
            pass
        if feature == design["number"]:
            design = None
    stories = numbers_after("closes", pull["body"])
    problems += cord.stopped_above(github, policy, pull, stories, design, feature)
    problems += cord.tier_problem(policy, report.tier, bool(designs))
    problems += cord.check_failures(github, policy, pull)
    return problems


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
    else:
        report.areas = policy.areas_for(paths) if report.tier == 2 else []
        named = design_numbers(pull["body"])
        checks = check_design if named else check_without_design
        checks(github, policy, pull, report, wait)
    report.problems += cord_problems(github, policy, pull, report)
    return report


def queued_pull_request(
    github: GitHub, queue_sha: str, queue_branch: str
) -> tuple[int, str, str]:
    """Return a queued pull request, its newest commit, and the commit it merges into.

    The branch name only says which one to look up. The commit's parents and the pull
    request have to agree with it.
    """
    name = QUEUE_BRANCH.fullmatch(queue_branch)
    if not name:
        raise Rejected("The merge queue's branch doesn't name one pull request.")
    number = int(name[1])
    pull = github.get(f"/pulls/{number}")
    if pull["number"] != number or pull["state"] != "open":
        raise Rejected(f"The merge queue's branch names #{number}, which isn't open.")
    commit = github.get(f"/git/commits/{queue_sha}")
    parents = [parent["sha"] for parent in commit["parents"]]
    head_sha: str = pull["head"]["sha"]
    if len(parents) != 2 or parents[1] != head_sha:
        raise Rejected(
            f"The merge queue's commit doesn't merge the newest commit of #{number}."
        )
    return number, head_sha, parents[0]


def check_queued(
    github: GitHub, policy: Policy, queue_sha: str, queue_branch: str
) -> Report:
    """Check the pull request that a merge queue commit merges, as it is now.

    This judges only that pull request's own changes. The commit can also contain others
    that are ahead of it in the queue, and each of those has its own check.
    """
    try:
        number, head_sha, onto = queued_pull_request(github, queue_sha, queue_branch)
    except Rejected as error:
        return Report(problems=[str(error)])
    report = check(github, policy, number, head_sha)
    # The check above compares with where the branch left main, and main can have changed
    # since. Git edits a file where main moved it, and a file that's new on the branch can
    # be on main already, so it's an edit now.
    judged = {change for _, change in report.files}
    merged = changes_between(github, onto, queue_sha)
    if report.passed and (other := [c.path for c in merged if c not in judged]):
        report.problems.append(
            "Merging this would change files in a way that the gate didn't check, "
            f"because `{BASE}` has changed: {quote_paths(other)}. Take in `{BASE}`, "
            "then check it again."
        )
    report.notes.append(f"The merge queue is merging #{number} at commit {head_sha}.")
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
    lines = [f"## Factory gate: {report.title}", ""]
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


def leave_to_the_queue(github: GitHub, commit: str) -> None:
    """Stop if the merge queue made this commit, because its own job reports on it."""
    branches = github.get_all(f"/git/matching-refs/heads/{QUEUE_BRANCHES}")
    if any(branch["object"]["sha"] == commit for branch in branches):
        raise Rejected(
            "The merge queue made this commit, so only the queue's own job reports on it."
        )


def check_and_report(
    commit: str,
    run_check: Callable[[GitHub, Policy], Report],
    may_report: Callable[[GitHub, str], None] = lambda github, commit: None,
) -> Report:
    """Run a check, with the App's result blocking the commit until that's done.

    `may_report` runs before each report, and raises an error to stop it.
    """
    github = GitHub.from_environment()
    app = sign_in(github.repo, github.api_url)
    try:
        may_report(github, commit)
        result = Result(app, commit, run_url())
        try:
            report = run_check(github, Policy.load())
        except GitHubError as error:
            report = unfinished(error)
        may_report(github, commit)
        result.finish(report.passed, report.title, render(report))
    finally:
        sign_out(app)
    return report


def unfinished(error: GitHubError) -> Report:
    return Report(problems=[f"Couldn't finish the check: {safe(str(error))}"])


def check_event(event: dict[str, Any]) -> Report:
    if "workflow_run" in event:
        run = event["workflow_run"]
        commit, branch = str(run["head_sha"]), str(run["head_branch"])
        return check_and_report(
            commit, lambda github, policy: check_queued(github, policy, commit, branch)
        )
    pull = event["pull_request"]
    number, commit = int(pull["number"]), str(pull["head"]["sha"])
    return check_and_report(
        commit,
        lambda github, policy: check(github, policy, number, commit),
        leave_to_the_queue,
    )


def main() -> int:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text("utf-8"))
    try:
        report = check_event(event)
    except GitHubError as error:
        # The App couldn't report. The merge queue's commit has no older result to go by,
        # so nothing can merge from it.
        report = unfinished(error)
    except Rejected as error:
        report = Report(problems=[str(error)])

    text = render(report)
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(text)
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
