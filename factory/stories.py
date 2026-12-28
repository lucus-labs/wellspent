"""Check what merging a design's pull request closes, and that its story is due."""

import re
import time
from typing import Any

from factory.github import GitHub, GitHubError
from factory.policy import Policy, same_login

# Everything GitHub could read as closing an issue, and a little more. Wrongly spotting
# one fails the check, but missing one could close the design. It only looks ahead, so one
# match can't use up another.
CLOSES = re.compile(
    r"(?<![a-z0-9])(?=(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)"
    r"(?:[\s:*_`\[<]*#"
    r"|[\s:*_`\[<]+(?:(?P<repo>[\w.-]+(?:/[\w.-]+)?)#|GH-"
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

    # Merging joins these: the branch's name comes just before the title, and a squash
    # lists the commits. A keyword at the end of one can reach a number in the next.
    texts = (pull["head"]["ref"], pull["title"], pull["body"] or "", *commits)
    text = "\n\n* ".join(texts)
    written = {
        f"{found['repo'] or found['linked'] or github.repo}#{int(found['number'])}"
        for found in CLOSES.finditer(text)
    } | {
        f"{found['linked']}#{int(found['number'])}"
        for found in CLOSES_LINK.finditer(text)
    }
    extra = {item.lower() for item in written | linked} - {only}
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


def _due_problem(
    github: GitHub, policy: Policy, design: int, number: int
) -> str | None:
    """Return why the issue isn't the design's story, or isn't due yet."""
    story = github.get(f"/issues/{number}")
    # A linked issue can be in another repository, so its number isn't enough.
    stories = github.get_all(f"/issues/{design}/sub_issues")
    if story["id"] not in {item["id"] for item in stories}:
        return f"#{number} isn't a story linked to design #{design}."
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
