"""Check what merging a design's pull request closes, and that its story is due."""

import re
import time
import unicodedata
from typing import Any

from factory.approved_text import feature_of
from factory.github import GitHub, GitHubError
from factory.policy import Policy, same_login

# Everything GitHub could read as closing an issue, and a little more. Wrongly spotting
# one fails the check, but missing one could close the design. It only looks ahead, so one
# match can't use up another. GitHub's names are at most 100 characters, and without that
# limit a long line takes minutes to read.
CLOSES = re.compile(
    r"(?<![a-z0-9])(?=(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)"
    r"(?:[\s:*_`\[<]*#"
    r"|[\s:*_`\[<]+(?:(?P<repo>[\w.-]{1,100}(?:/[\w.-]{1,100})?)#|GH-"
    r"|https?://[\w.-]+/(?P<linked>[\w.-]+/[\w.-]+)/(?:issues|pull)/))"
    r"(?P<number>[0-9]+))",
    re.IGNORECASE,
)
# The address behind a link, which its text can hide: "Closes [#1](https://...)".
CLOSES_LINK = re.compile(
    r"(?<![a-z0-9])(?=(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)[\s:*_`<]*\[[^\]\n]*\]\("
    r"[\s<]*https?://[\w.-]+/(?P<linked>[\w.-]+/[\w.-]+)/(?:issues|pull)/"
    r"(?P<number>[0-9]+))",
    re.IGNORECASE,
)

# GitHub still reads this repository's old name as this repository.
FORMER_NAME = "lucusc/wellspent"

PLANNED = re.compile(r"\s*\[\s*(epic|feature|design|story)\s*\]")


def visible(body: str | None) -> str:
    """Return a description without its hidden comments."""
    return re.sub(r"<!--.*?(-->|\Z)", "", body or "", flags=re.DOTALL)


def numbers_after(word: str, body: str | None) -> set[int]:
    """Return the issues on lines that hold only a word and a number: "Design: #12"."""
    return {
        int(number)
        for number in re.findall(
            rf"^[ \t]*{word}[ \t]*#([0-9]{{1,9}})[ \t]*\r?$",
            visible(body),
            re.IGNORECASE | re.MULTILINE,
        )
    }


def _issue(github: GitHub, repo: str | None, number: str) -> str:
    """Name an issue like "owner/repo#50", in lower case, with this repository's name now."""
    repo = (repo or github.repo).lower()
    if repo == FORMER_NAME:
        repo = github.repo.lower()
    return f"{repo}#{int(number)}"


def _written(github: GitHub, pull: dict[str, Any], commits: list[str]) -> set[str]:
    """Return every issue the pull request's own text could close, in lower case."""
    # Merging joins these: the branch's name comes just before the title, and a squash
    # lists the commits. A keyword at the end of one can reach a number in the next.
    texts = (pull["head"]["ref"], pull["title"], pull["body"] or "", *commits)
    text = "\n\n* ".join(texts)
    return {
        _issue(github, found["repo"] or found["linked"], found["number"])
        for found in CLOSES.finditer(text)
    } | {
        _issue(github, found["linked"], found["number"])
        for found in CLOSES_LINK.finditer(text)
    }


def closing_problem(
    github: GitHub,
    pull: dict[str, Any],
    allowed: int,
    commits: list[str],
    wait: float,
    *,
    must_close: bool,
) -> str | None:
    """Return why merging would close anything but one issue, or miss a needed one."""
    only = f"{github.repo}#{allowed}".lower()
    # GitHub updates its own list shortly after the description changes.
    for attempt in range(3):
        if attempt:
            time.sleep(wait)
        linked = github.issues_closed_by(pull["number"])
        if linked == {only} or not (linked or must_close):
            break

    extra = (_written(github, pull, commits) | linked) - {only}
    if extra:
        names = sorted(item.removeprefix(github.repo.lower()) for item in extra)
        return (
            f"The only issue this may close is #{allowed}, and it would also close "
            f"{', '.join(names)}. Check the branch name, the title, the description, "
            "every commit message, and the issues linked in the sidebar."
        )
    if must_close and only not in linked:
        return (
            f"GitHub doesn't show this closing #{allowed}. Put `Closes #{allowed}` on "
            "its own line as plain text, not in a code block. If it's already there, "
            "edit the description to check again."
        )
    return None


def _kinds(policy: Policy, issue: dict[str, Any]) -> list[str]:
    """Return the kinds of planned work an issue's title and approvals say it is."""
    title = unicodedata.normalize("NFKC", issue["title"]).casefold()
    named = PLANNED.match(title)
    labels = {label["name"] for label in issue["labels"]}
    approved = ["feature"] if policy.labels["feature_approved"] in labels else []
    return [named[1], *approved] if named else approved


def open_designs(github: GitHub, policy: Policy) -> list[dict[str, Any]]:
    """Return the open issues whose titles say they are designs."""
    return [
        issue
        for issue in github.get_all("/issues?state=open")
        if "pull_request" not in issue and "design" in _kinds(policy, issue)
    ]


def planned_kind(github: GitHub, policy: Policy, issue: dict[str, Any]) -> str | None:
    """Return whether an issue is an epic, feature, design or story, if it's any."""
    if kinds := _kinds(policy, issue):
        return kinds[0]
    parent = github.parent_of(issue["number"])
    parents = {"design", "feature"}
    return "story" if parent and parents & set(_kinds(policy, parent)) else None


def is_feature(policy: Policy, issue: dict[str, Any]) -> bool:
    """Return whether an issue's title says it is a feature."""
    title = unicodedata.normalize("NFKC", issue["title"]).casefold()
    named = PLANNED.match(title)
    return bool(named and named[1] == "feature")


def feature_above(policy: Policy, parent: dict[str, Any]) -> int | None:
    """Return the feature a story's parent is, or is for.

    A new feature has no design, so its stories sit directly under it. An older story's
    parent is a design, which names its feature. Raises Unclear if a design doesn't say.
    """
    if is_feature(policy, parent):
        return parent["number"]
    return feature_of(parent)


def closed_by_merging(
    github: GitHub, pull: dict[str, Any], commits: list[str], wait: float
) -> set[str]:
    """Return every issue that merging could close, like "owner/repo#50"."""
    written = _written(github, pull, commits)
    # GitHub updates its own list shortly after the description changes.
    for attempt in range(3):
        if attempt:
            time.sleep(wait)
        linked = github.issues_closed_by(pull["number"])
        if linked <= written:
            break
    return written | linked


def planned_work_closed(
    github: GitHub,
    policy: Policy,
    pull: dict[str, Any],
    commits: list[str],
    wait: float,
) -> list[str]:
    """Return the epics, features, designs and stories that merging would close."""
    numbers = set()
    for item in closed_by_merging(github, pull, commits, wait):
        repo, _, issue_number = item.partition("#")
        # A name without an owner could still mean this repository.
        if "/" not in repo or repo == github.repo.lower():
            numbers.add(int(issue_number))

    planned = []
    for number in sorted(numbers):
        try:
            issue = github.get(f"/issues/{number}")
        except GitHubError as error:
            raise GitHubError(
                f"This seems to close issue {number}, which GitHub did not return. If "
                f"that is a mistake, remove it from the text or commit messages. {error}"
            ) from error
        if "pull_request" in issue:
            continue
        if kind := planned_kind(github, policy, issue):
            planned.append(f"{kind} #{number}")
    return planned


def _due_problem(
    github: GitHub, policy: Policy, design: int, number: int
) -> str | None:
    """Return why the issue isn't its parent's story, or isn't due yet.

    The parent is a design, or the feature itself when the feature has no design.
    """
    story = github.get(f"/issues/{number}")
    # A linked issue can be in another repository, so its number isn't enough.
    stories = github.get_all(f"/issues/{design}/sub_issues")
    if story["id"] not in {item["id"] for item in stories}:
        parent = github.get(f"/issues/{design}")
        kind = (
            "feature" if parent["title"].casefold().startswith("[feature") else "design"
        )
        return f"#{number} isn't a story linked to {kind} #{design}."
    if not same_login(story["user"], policy.owner):
        return f"Story #{number} wasn't filed from @{policy.owner}'s account."
    if story["state"] != "open":
        return f"Story #{number} is already closed. Each pull request needs its own."
    if story["locked"] is not True:
        return f"Story #{number} isn't locked. Ask the owner to check and lock it."

    waits_for = github.get_all(f"/issues/{number}/dependencies/blocked_by")
    summary = story.get("issue_dependencies_summary") or {}
    if summary.get("total_blocked_by") != len(waits_for):
        raise GitHubError(f"GitHub didn't list everything that #{number} waits for.")
    unfinished = [
        f"#{other['number']}"
        for other in waits_for
        if other["state"] != "closed" or other["state_reason"] != "completed"
    ]
    if unfinished:
        return (
            f"Story #{number} waits for {', '.join(unfinished)}, which must be closed "
            "as completed first."
        )
    return None


def story_problems(
    github: GitHub,
    policy: Policy,
    design: int,
    pull: dict[str, Any],
    commits: list[str],
    wait: float,
) -> list[str]:
    """Return what stops a pull request from delivering one story of a design."""
    named = numbers_after("closes", pull["body"])
    if len(named) != 1:
        found = "none" if not named else f"{len(named)} issues"
        problem = (
            f"Design #{design} has a feature, so this must close exactly one of the "
            f"design's stories, and it names {found}. Put it on its own line in the "
            "description, like `Closes #13`."
        )
        return [problem]
    number = named.pop()
    problems = (
        _due_problem(github, policy, design, number),
        closing_problem(github, pull, number, commits, wait, must_close=True),
    )
    return [problem for problem in problems if problem]
