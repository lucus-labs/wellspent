"""Check, file and label Wellspent issues, and list approved work that's waiting.

Changes nothing on GitHub unless run with --apply.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from factory.approved_text import Unclear, feature_of, folders_of
from factory.gate import (
    NotApproved,
    Report,
    check_approval,
    check_feature,
)
from factory.github import GitHub, GitHubError
from factory.policy import Policy, folders_in, is_plain_path, is_under, same_login

Issue = dict[str, Any]

GUARDED = "factory:guarded"
NEEDS_OWNER, READY = "factory:needs-owner", "factory:ready"
LABELS = {GUARDED, NEEDS_OWNER, READY}

# These match the issue forms. A test compares them.
HEADINGS = {
    "epic": ["Who it's for", "Outcome", "Limits", "Possible features"],
    "feature": [
        "Epic",
        "Outcome",
        "Who it's for",
        "Included",
        "Not included",
        "How it works",
        "What's saved and why",
        "Acceptance criteria",
        "Sources",
        "Open decisions",
    ],
    "design": [
        "Feature",
        "What and why",
        "Acceptance criteria",
        "Stories",
        "Technical design",
        "Folders",
        "Risks",
        "Tests",
        "Checks CI can't do",
        "How to undo it",
        "UX review",
    ],
    "story": [
        "Design",
        "Outcome",
        "Acceptance criteria",
        "Technical design",
        "Tests",
        "Folders",
        "Waits for",
        "UX review",
    ],
}
UX_OPTIONS = [
    "Wording about money",
    "Navigation",
    "New required fields",
    "Actions that delete or can't be undone",
    "None of these",
]
# The heading that names each type's parent.
PARENTS = {"feature": "Epic", "design": "Feature"}
DELIVERS = "After this merges, you can "
PREPARES = re.compile(r"This only prepares for story (\d+): \S")
NUMBER = r"#([1-9][0-9]{0,8})"
BACK_END = ("src/api", "src/engine", "src/taxdata")
SCREENS = "src/web/src"
# A path GitHub shows as it's written. Without backticks, underscores can become italics.
FOLDER_LINE = re.compile(
    r"(?:[-*] )?(?:`[^`\s*]+?(?:/\*\*)?`"
    r"|(?!www\.)[a-zA-Z0-9.](?:[a-zA-Z0-9./-]|(?<=[a-zA-Z0-9])_(?=[a-zA-Z0-9]))*"
    r"(?:/\*\*)?)"
)
NOT_FILED: Issue = {"number": 0, "id": 0, "labels": [], "locked": False}


class Stop(Exception):
    """Something isn't right, so nothing more may be changed."""


@dataclass
class Filing:
    """What an issue should look like once it's filed."""

    kind: str
    title: str
    body: str
    labels: set[str] = field(default_factory=set)
    parent: int | None = None
    after: list[Issue] = field(default_factory=list)


@dataclass
class Story:
    """One story as a design describes it."""

    number: int
    title: str
    outcome: str
    criteria: list[str]
    folders: list[str]
    waits_for: set[int]


def stop_on(problems: list[str]) -> None:
    if problems:
        raise Stop("\n".join(["Fix these first:", *(f"- {item}" for item in problems)]))


# Reading drafts


def tidy(text: str | None) -> str:
    return (text or "").replace("\r\n", "\n").strip()


def one_line(text: str) -> str:
    return " ".join(text.split())


def prefix(kind: str) -> str:
    return f"[{kind.capitalize()}] "


def read_draft(kind: str, text: str) -> tuple[str, str]:
    """Split a draft into the title GitHub should show and the body."""
    first, _, body = tidy(text).partition("\n")
    title = first.removeprefix("# ").strip().removeprefix(prefix(kind)).strip()
    if not first.startswith("# ") or not title or title.startswith("["):
        raise Stop(f"Start with a title, like `# {prefix(kind)}Title`.")
    return prefix(kind) + title, tidy(body)


def sections(body: str | None) -> dict[str, str]:
    parts = re.split(r"^### (.+)$", tidy(body), flags=re.MULTILINE)
    return {
        name.strip(): text.strip().replace("_No response_", "")
        for name, text in zip(parts[1::2], parts[2::2], strict=True)
    }


# A line that starts with a criterion's number, whatever marks come before it.
ANOTHER = r"(?:[ \t]*\d+[.)][ \t]+)?(?:[^\w(\n]|_|\[[xX]\])*[FN]\d+[*_]*[.:)]"
# After `None:`, one that starts with an N number, even with no punctuation after it.
UNDER_NONE = r"(?:[^\w\n]|_|\[[xX]\]|\d+[.)])*N\d"


def criteria_in(body: str | None) -> tuple[dict[str, str], list[str]]:
    """Read the numbered acceptance criteria, and what's wrong with them."""
    found: dict[str, str] = {}
    groups = re.fullmatch(
        r"\*\*Functional\*\*\n(.+?)\n\*\*Non-functional\*\*\n(.+)",
        sections(body).get("Acceptance criteria", ""),
        re.DOTALL,
    )
    if not groups:
        return found, [
            "Acceptance criteria needs `**Functional**` and `**Non-functional**` lists."
        ]
    problems = []
    for letter, text in zip("FN", groups.groups(), strict=True):
        none = letter == "N" and re.match(r"None: *\w", text.strip())
        listed = r"\s*(?:[-*+]|\d+[.)]) "
        if none and not re.search(rf"\n(?:{listed}|{ANOTHER}|{UNDER_NONE})", text):
            continue
        for item in re.split(r"^- ", f"\n{text.strip()}", flags=re.MULTILINE):
            if not item.strip():
                continue
            match = re.fullmatch(rf"({letter}[1-9]\d*)\. (\S.*)", item, re.DOTALL)
            if not match or re.search(rf"\n{ANOTHER}", item):
                problems.append(
                    f"Write each criterion like `- {letter}1. Text`, not "
                    f"`{one_line(item)[:60]}`. Don't start any other line with a "
                    "criterion's number. If no non-functional criteria apply, write "
                    "`None:` and why."
                )
            elif match[1] in found:
                problems.append(f"{match[1]} is used twice. Give each its own number.")
            else:
                found[match[1]] = one_line(match[2])
        if letter == "F" and not text.strip():
            problems.append("The Functional list is empty.")
    return found, problems


def parent_of(kind: str, body: str | None) -> int | None:
    """Return the issue a feature or design belongs under, or None if it says none."""
    name = PARENTS[kind]
    text = sections(body).get(name, "")
    if number := re.fullmatch(NUMBER, text):
        return int(number[1])
    if re.match(r"None: *\w", text):
        return None
    raise Stop(f"{name} must be a number, like `#12`, or `None:` and a reason.")


def story_ref(body: str | None) -> tuple[int, int, bool]:
    """Return a story's design, its number there, and whether it's only part of it."""
    match = re.fullmatch(
        rf"{NUMBER}, (part of )?story ([1-4])", sections(body).get("Design", "")
    )
    if not match:
        raise Stop("Design must say which story this is, like `#13, story 1`.")
    return int(match[1]), int(match[3]), bool(match[2])


def waits_in(body: str | None) -> set[int]:
    text = sections(body).get("Waits for", "")
    if not re.fullmatch(rf"Nothing\.?|{NUMBER}(, {NUMBER})*", text):
        raise Stop("Waits for must be `Nothing`, or stories like `#14` or `#14, #15`.")
    return {int(number) for number in re.findall(NUMBER, text)}


def stories_in(body: str | None) -> tuple[list[Story], list[str]]:
    """Read the stories a design lists, and what's wrong with how they're written."""
    text = sections(body).get("Stories", "")
    start, *parts = re.split(r"^#### (\d+)\. (.+)$", text, flags=re.MULTILINE)
    stories, problems = [], []
    if start.strip() or parts[::3] != [str(n + 1) for n in range(len(parts) // 3)]:
        problems.append("Start each story with `#### 1. Title`, numbered in order.")
    for number, title, about in zip(parts[::3], parts[1::3], parts[2::3], strict=True):
        found = re.fullmatch(
            r"(.+?)\n+- \*\*Criteria:\*\* (.+)\n- \*\*Folders:\*\* (.+)\n"
            r"- \*\*Waits for:\*\* (.+)\n- \*\*Technical design:\*\* (\S.*)",
            about.strip(),
            re.DOTALL,
        )
        if not found:
            problems.append(
                f"Story {number} needs its outcome, then `- **Criteria:**`, "
                "`- **Folders:**`, `- **Waits for:**` and `- **Technical design:**`."
            )
            continue
        criteria = found[2].split(", ")
        if not all(re.fullmatch(r"[FN][1-9]\d*", item) for item in criteria):
            problems.append(f"Story {number} must list criteria like `F1, F2, N1`.")
        if not re.fullmatch(r"Nothing\.?|story \d+(, story \d+)*", found[4]):
            problems.append(
                f"Story {number} must wait for `Nothing`, or for `story 1`."
            )
        waits_for = {int(item) for item in re.findall(r"story (\d+)", found[4])}
        if any(not 0 < item < int(number) for item in waits_for):
            problems.append(f"Story {number} can only wait for an earlier story.")
        listed = "\n".join(["### Folders", *found[3].split(",")])
        stories.append(
            Story(
                int(number),
                title.strip(),
                one_line(found[1]),
                criteria,
                folders_in(listed),
                waits_for,
            )
        )
    return stories, problems


# Checking drafts


def guarded(policy: Policy, paths: list[str]) -> list[str]:
    return [path for path in paths if policy.tier_of_folder(path) > 1]


def uncovered(policy: Policy, paths: list[str], listed: list[str]) -> list[str]:
    """Return the paths that a design should list but doesn't."""
    counted = guarded(policy, paths) if guarded(policy, listed) else paths
    return [path for path in counted if not any(is_under(path, g) for g in listed)]


def path_problems(policy: Policy, paths: list[str]) -> list[str]:
    return [
        f"`{path}` isn't a plain path from the repository root."
        if not is_plain_path(path)
        else f"`{path}` is Tier 3 or never allowed, so leave it out."
        for path in paths
        if not is_plain_path(path) or policy.tier_of_folder(path) > 2
    ]


def folder_problems(policy: Policy, body: str) -> list[str]:
    """Return why the gate, the picker or this script can't read the Folders list."""
    # Not sections(), because the spaces before the first path matter.
    text = re.split(r"^### Folders[ \t]*$", body, maxsplit=1, flags=re.MULTILINE)[-1]
    lines = re.split(r"^### ", text, maxsplit=1, flags=re.MULTILINE)[0].splitlines()
    problems = [
        f"`{line.strip()}` must be one path on its own line, like `src/api/app` or "
        "`- src/api/app`, with no spaces before it. Use backticks if a name starts or "
        "ends with an underscore."
        for line in filter(str.strip, lines)
        if not FOLDER_LINE.fullmatch(line.rstrip())
    ]
    return problems or path_problems(policy, folders_in(body))


def story_folder_problem(paths: list[str], *, prepares: bool) -> str | None:
    """Return why a story would leave nothing to try, going by its folders."""

    def covers(path: str, root: str) -> bool:
        return is_under(path, root) or is_under(root, path)

    screens = [
        path
        for path in paths
        if covers(path, SCREENS) and not re.search(r"\.(test|spec)\.|/tests\b", path)
    ]
    if screens or prepares:
        return None
    # A Dockerfile packages the app, so it isn't back-end code even inside src/api.
    code = [path for path in paths if path.split("/")[-1] != "Dockerfile"]
    if any(covers(path, root) for path in code for root in BACK_END):
        return (
            "covers the API, database, calculations or tax data but no screen, so "
            "there's nothing to try after it merges. Add the screen, or combine it with "
            "the story that has one."
        )
    return None


# A list item or quote can hold a heading, and the gate counts it.
INSIDE = r"(?:(?:>|(?:[-*+]|\d+[.)])[ \t])[ \t]*)*"


def shape_problems(policy: Policy, kind: str, body: str) -> list[str]:
    parts, wanted = sections(body), HEADINGS[kind]
    problems = []
    has_feature = re.fullmatch(NUMBER, parts.get("Feature", ""))
    if kind == "design" and not has_feature and not parts.get("Stories"):
        # GitHub's form still adds the heading when it's left empty.
        parts.pop("Stories", None)
        wanted = [name for name in wanted if name != "Stories"]
        body = re.sub(r"(?m)^### Stories\s*(_No response_\s*)?(?=^###)", "", body)
    problems += [f"{name} is empty." for name, text in parts.items() if not text]
    found = re.findall(
        rf"^[ \t]*({INSIDE}#{{1,3}}[ \t]+.+?)[ \t]*$", body, re.MULTILINE
    )
    if found != [f"### {name}" for name in wanted] or not body.startswith("### "):
        problems.append(
            f"Use exactly these ### headings, in order: {', '.join(wanted)}. Any other "
            "line that starts with one to three # counts too, even in a code block."
        )
    for name in re.findall(rf"^[ \t]*{INSIDE}#{{4,6}}[ \t]+(.+)$", body, re.MULTILINE):
        letters = "".join(filter(str.isalpha, name))
        if not letters.isascii() or letters.lower() in ("feature", "folders"):
            problems.append(
                f"Rename the heading `{name.strip()}`. The gate refuses letters outside "
                "A to Z, and a second Feature or Folders heading."
            )
    if re.search(
        rf"^[ \t]*{INSIDE}(=+|-+)[ \t]*$|<h[1-6]\b",
        re.sub(r"`[^`\n]+`", "code", body),
        re.MULTILINE | re.IGNORECASE,
    ):
        problems.append(
            "Write headings only with #, and leave out lines of only dashes or equals "
            "signs, which make a heading of the line above."
        )
    if "<!--" in body:
        problems.append("Take out the hidden comments.")
    if "Folders" in wanted:
        problems += folder_problems(policy, body)
    if "UX review" in wanted:
        picked = parts.get("UX review", "").split(", ")
        alone = UX_OPTIONS[-1] in picked and len(picked) > 1
        if alone or not set(picked) <= set(UX_OPTIONS):
            problems.append(
                "UX review must be one or more of these, separated by commas: "
                f"{', '.join(UX_OPTIONS)}. The last one goes on its own."
            )
    if "Acceptance criteria" in wanted:
        problems += criteria_in(body)[1]
    return problems


def outcome_problem(outcome: str) -> str | None:
    if outcome.startswith(DELIVERS) or PREPARES.match(outcome):
        return None
    return (
        f"must start with `{DELIVERS.strip()}`, or with `This only prepares for story "
        "2:` and that story's number."
    )


def design_problems(policy: Policy, body: str) -> list[str]:
    """Return what's wrong with a design, apart from how it matches its feature."""
    problems = shape_problems(policy, "design", body)
    paths = folders_in(body)
    try:
        has_feature = parent_of("design", body) is not None
    except Stop as error:
        return [*problems, str(error)]
    if guarded(policy, paths) not in ([], paths):
        problems.append("Folders mixes guarded and open paths. List only the guarded.")
    if not has_feature:
        if sections(body).get("Stories"):
            problems.append("A design without a feature has no stories.")
        if paths and not guarded(policy, paths):
            problems.append("This uses only open folders, so it needs no design.")
        return problems

    stories, unreadable = stories_in(body)
    if unreadable:
        return problems + unreadable
    if not 2 <= len(stories) <= 4:
        problems.append(
            f"A design with a feature has two to four stories. This has {len(stories)}."
        )
    if sum(bool(PREPARES.match(story.outcome)) for story in stories) > 1:
        problems.append("Only one story in a design can just prepare for another.")
    known = criteria_in(body)[0]
    for story in stories:
        name = f"Story {story.number}"
        if problem := outcome_problem(story.outcome):
            problems.append(f"{name} {problem}")
        prepares = PREPARES.match(story.outcome)
        if prepares and not story.number < int(prepares[1]) <= len(stories):
            problems.append(f"{name} must prepare for a later story.")
        if not story.folders:
            problems.append(f"{name} lists no folders.")
        if problem := story_folder_problem(story.folders, prepares=bool(prepares)):
            problems.append(f"{name} {problem}")
        problems += path_problems(policy, story.folders)
        problems += [
            f"{name} needs `{path}`, which the design's Folders doesn't cover."
            for path in uncovered(policy, story.folders, paths)
        ]
        problems += [
            f"{name} lists {number}, which isn't in Acceptance criteria."
            for number in story.criteria
            if number not in known
        ]
        if not any(number.startswith("F") for number in story.criteria):
            problems.append(f"{name} needs at least one functional criterion.")
    problems += [
        f"No story has {number}. Give it to at least one."
        for number in known
        if not any(number in story.criteria for story in stories)
    ]
    return problems + [
        f"No story uses `{path}`, so take it out of the design's Folders."
        for path in paths
        if not any(is_under(item, path) for story in stories for item in story.folders)
    ]


def is_small(design: str, feature: str) -> bool:
    """Return whether the owner can approve both in one sitting."""
    decisions = sections(tidy(feature)).get("Open decisions", "")
    return len(stories_in(design)[0]) == 2 and decisions.rstrip(".") == "None"


def draft_problems(policy: Policy, kind: str, body: str) -> list[str]:
    """Return what's wrong with a draft, without looking at any other issue."""
    if kind == "design":
        return design_problems(policy, body)
    problems = shape_problems(policy, kind, body)
    outcome = one_line(sections(body).get("Outcome", ""))
    try:
        if kind == "feature":
            if not re.fullmatch(r"You can ((?!\. ).)+\.", outcome):
                problems.append("Outcome must be one sentence starting with `You can`.")
            parent_of(kind, body)
        elif kind == "story":
            if problem := outcome_problem(outcome):
                problems.append(f"Outcome {problem}")
            prepares = bool(PREPARES.match(outcome))
            if problem := story_folder_problem(folders_in(body), prepares=prepares):
                problems.append(f"This {problem}")
            story_ref(body)
            waits_in(body)
    except Stop as error:
        problems.append(str(error))
    return problems


def wording_problems(ours: dict[str, str], theirs: dict[str, str], who: str) -> Any:
    for number, text in theirs.items():
        if number not in ours:
            yield f"This leaves out {number} from the {who}: {text}"
        elif ours[number] != text:
            yield f"This rewords {number}. The {who} says: {text}"


def feature_mismatches(body: str, feature: str) -> list[str]:
    """Return how a design's criteria differ from its feature's."""
    ours, (theirs, unreadable) = criteria_in(body)[0], criteria_in(feature)
    problems = [f"In the feature: {problem}" for problem in unreadable]
    problems += wording_problems(ours, theirs, "feature")
    if not theirs:
        problems.append("The feature has no numbered acceptance criteria.")
    return problems + [
        f"This adds {number}, but only a feature can add a functional criterion."
        for number in ours
        if number.startswith("F") and number not in theirs
    ]


def story_from(body: str, design: str) -> Story:
    number = story_ref(body)[1]
    for story in stories_in(design)[0]:
        if story.number == number:
            return story
    raise Stop(f"The design has no story {number}.")


def design_mismatches(
    policy: Policy, title: str, body: str, design: str, folders: list[str]
) -> list[str]:
    """Return how a story differs from the approved design that covers it."""
    story, part = story_from(body, design), story_ref(body)[2]
    ours, everything = criteria_in(body)[0], criteria_in(design)[0]
    theirs = {number: everything[number] for number in story.criteria}
    outcome, paths = one_line(sections(body)["Outcome"]), folders_in(body)
    problems = [
        f"The design doesn't give {number} to story {story.number}."
        for number in ours
        if number not in theirs
    ]
    if part:
        theirs = {number: text for number, text in theirs.items() if number in ours}
        if PREPARES.match(outcome) and not PREPARES.match(story.outcome):
            problems.append("Only a story the design says prepares can just prepare.")
    else:
        if title != prefix("story") + story.title:
            problems.append(f"The design calls this story `{story.title}`.")
        if outcome != story.outcome:
            problems.append(f"The design's outcome for this is: {story.outcome}")
    problems += wording_problems(ours, theirs, "design")
    problems += [
        f"The design doesn't give `{path}` to story {story.number}."
        for path in paths
        if not any(is_under(path, item) for item in story.folders)
    ]
    return problems + [
        f"The design's Folders doesn't cover `{path}`. Ask the owner."
        for path in uncovered(policy, paths, folders)
    ]


def order_problems(body: str, design: str, others: list[Issue]) -> list[str]:
    """Return how the stories this waits for differ from the approved design.

    `others` are the design's other stories that are open or finished.
    """
    _, number, part = story_ref(body)
    waiting, due = waits_in(body), story_from(body, design).waits_for
    problems = []
    if waiting - {item["number"] for item in others}:
        problems.append(
            "Waits for can only name other stories of its design that are open or "
            "finished."
        )
    filed = by_story(others)
    given = {
        same
        for same, items in filed.items()
        if waiting & {item["number"] for item in items}
    }
    if part:
        given -= {number}
    if given != due:
        named = ", ".join(f"story {item}" for item in sorted(due)) or "nothing"
        problems.append(f"The design says this waits for {named}.")
    for earlier in stories_in(design)[0]:
        if earlier.number not in due & given:
            continue
        items = filed[earlier.number]
        name, left = f"Story {earlier.number}", ", ".join(left_over(earlier, items))
        if missing := {item["number"] for item in items} - waiting:
            missed = ", ".join(f"#{item}" for item in sorted(missing))
            problems.append(
                f"This must also wait for {missed}, part of story {earlier.number}."
            )
        elif left and all(story_ref(item["body"])[2] for item in items):
            problems.append(f"{name} still needs another part for {left}.")
        elif left:
            problems.append(
                f"{name} was filed without {left}. Add it there if that isn't "
                "finished. Otherwise the design must give it to a later story."
            )
    return problems


def by_story(filed: list[Issue]) -> dict[int, list[Issue]]:
    """Group filed stories by their number in the design."""
    found: dict[int, list[Issue]] = {}
    for item in filed:
        try:
            number = story_ref(item["body"])[1]
        except Stop as error:
            raise Stop(f"Fix #{item['number']} first: {error}") from error
        found.setdefault(number, []).append(item)
    return found


def names_design(story: Issue, design: int) -> bool:
    try:
        return story_ref(story["body"])[0] == design
    except Stop:
        return False


def left_over(story: Story, filed: list[Issue]) -> list[str]:
    """Return a story's criteria that none of its filed parts have."""
    covered = {number for item in filed for number in criteria_in(item["body"])[0]}
    return [number for number in story.criteria if number not in covered]


# GitHub


def names(issue: Issue) -> set[str]:
    return {label["name"] for label in issue["labels"]}


def ids_of(issues: list[Issue]) -> set[int]:
    """Return the IDs. A linked issue can be elsewhere, so numbers aren't enough."""
    return {issue["id"] for issue in issues}


def is_story(issue: Issue) -> bool:
    """Return whether this is a story, even if someone changed how its title starts."""
    if issue["title"].startswith(prefix("story")):
        return True
    try:
        return bool(story_ref(issue["body"]))
    except Stop:
        return False


def finished(issue: Issue) -> bool:
    return bool(issue["state"] == "closed" and issue["state_reason"] == "completed")


class Issues:
    def __init__(
        self, github: GitHub, policy: Policy, guide: str, *, apply: bool = False
    ) -> None:
        self.github, self.policy, self.apply = github, policy, apply
        self.ready_allowed = "designs-and-stories" in guide

    def change(self, says: str, method: str, path: str, body: Any = None) -> Any:
        """Make one change. Nothing else in this script sends any."""
        print(says if self.apply else f"Preview: {says}")
        if self.apply:
            path = f"/repos/{self.github.repo}{path}"
            return self.github.request(method, path, body)
        return None

    def require_labels(self, labels: set[str]) -> None:
        """Stop if a label is missing, because GitHub would create it."""
        if refused := labels - LABELS:
            raise Stop(f"This script can't add {', '.join(sorted(refused))}.")
        existing = {label["name"] for label in self.github.get_all("/labels")}
        if missing := labels - existing:
            raise Stop(f"Ask the owner to create {', '.join(sorted(missing))}.")

    def set_label(self, issue: Issue, label: str, wanted: bool) -> None:
        number = issue["number"]
        path = f"/issues/{number}/labels"
        if wanted and label not in names(issue):
            self.require_labels({label})
            self.change(f"#{number}: add {label}", "POST", path, {"labels": [label]})
        elif not wanted and label in names(issue):
            self.change(f"#{number}: remove {label}", "DELETE", f"{path}/{label}")

    def paused(self) -> bool:
        label = self.policy.labels["paused"]
        return bool(self.github.get_all(f"/issues?state=all&labels={label}"))

    def children(self, number: int) -> list[Issue]:
        return self.github.get_all(f"/issues/{number}/sub_issues")

    def waits_for(self, number: int) -> list[Issue]:
        return self.github.get_all(f"/issues/{number}/dependencies/blocked_by")

    def approved_feature(self, feature: Issue) -> None:
        """Stop unless the gate would accept the owner's approval of a feature."""
        try:
            check_approval(self.github, self.policy, feature, "feature", Report())
        except NotApproved as error:
            raise Stop(str(error)) from error

    def approved_design(self, design: Issue) -> tuple[int | None, list[str]]:
        """Return a design's feature and folders. Stop if the gate would refuse it."""
        github, policy, report = self.github, self.policy, Report()
        number = design["number"]
        try:
            at = check_approval(github, policy, design, "design", report)
            feature, folders = feature_of(design), folders_of(design)
            if feature is not None:
                check_feature(github, policy, feature, design, at, report)
        except NotApproved as error:
            raise Stop(str(error)) from error
        except Unclear as error:
            raise Stop(f"Design #{number} {error}.") from error
        return feature, folders

    def check_parent(self, kind: str, number: int, body: str) -> Issue:
        """Return the parent. Stop unless this can be filed under it."""
        parent = self.github.get(f"/issues/{number}")
        if kind == "story":
            if self.approved_design(parent)[0] is None:
                raise Stop(
                    f"Design #{number} has no feature, so it has no stories. Build it "
                    "in one pull request."
                )
            return parent
        above = PARENTS[kind].lower()
        if (
            "pull_request" in parent
            or parent["state"] != "open"
            or not parent["title"].startswith(prefix(above))
            or not same_login(parent["user"], self.policy.owner)
        ):
            raise Stop(f"#{number} isn't an open {above} the owner filed.")
        if kind == "design" and not is_small(body, parent["body"]):
            try:
                self.approved_feature(parent)
            except Stop as error:
                raise Stop(
                    f"{error} Only a small feature's design can be filed before that: "
                    "one with two stories, and `None` under Open decisions."
                ) from error
        return parent

    # Filing

    def file_draft(self, kind: str, draft: str, *, ask: bool = False) -> None:
        title, body = read_draft(kind, draft)
        stop_on(draft_problems(self.policy, kind, body))
        if kind == "story":
            self.file(self.story_filing(title, body, ask=ask))
            return
        # An epic only sets direction. The others wait for the owner's approval.
        new = Filing(kind, title, body, set() if kind == "epic" else {NEEDS_OWNER})
        if kind in PARENTS and (parent := parent_of(kind, body)):
            above = self.check_parent(kind, parent, body)
            if kind == "design":
                stop_on(feature_mismatches(body, above["body"]))
                # Last, because previewing a design's new title expects only this.
                stop_on(
                    [
                        f"Feature #{parent} already has an open design, "
                        f"#{other['number']}."
                        for other in self.designs_of(
                            parent, self.github.get_all("/issues?state=open")
                        )
                        if other["title"] != title
                    ]
                )
            new.parent = parent
        self.file(new)

    def designs_of(self, feature: int, among: list[Issue]) -> list[Issue]:
        """Return the owner's designs that name a feature or are linked under it."""
        linked, label = self.children(feature), self.policy.labels["design_approved"]

        def belongs(issue: Issue) -> bool:
            # The text still finds one after a rename, and the link if it's unreadable.
            try:
                if parent_of("design", issue["body"]) == feature:
                    return True
            except Stop:
                pass
            return issue["id"] in ids_of(linked) and (
                issue["title"].startswith(prefix("design")) or label in names(issue)
            )

        return [
            issue
            for issue in among
            if "pull_request" not in issue
            and same_login(issue["user"], self.policy.owner)
            and belongs(issue)
        ]

    def feature_problems(self, design: str) -> list[str]:
        """Return how an approved design differs from its feature as it is now."""
        feature = self.github.get(f"/issues/{parent_of('design', design)}")
        return feature_mismatches(design, feature["body"])

    def story_filing(self, title: str, body: str, *, ask: bool) -> Filing:
        parent, number, part = story_ref(body)
        design = self.check_parent("story", parent, body)
        paths, text = folders_in(body), tidy(design["body"])
        stop_on(design_problems(self.policy, text))
        stop_on(self.feature_problems(text))
        problems = design_mismatches(self.policy, title, body, text, folders_of(design))

        linked = [item for item in self.children(parent) if is_story(item)]
        others = [item for item in linked if item["title"] != title]
        if sum(item["state"] == "open" for item in others) >= 2:
            problems.append(f"Design #{parent} already has two unfinished stories.")
        # One that was closed without being finished can be filed again.
        kept = [
            item
            for item in linked
            if finished(item) or (item["state"] == "open" and item in others)
        ]
        same = by_story(kept).get(number, [])
        problems += [
            f"Story {number} is already filed as #{item['number']}."
            for item in same
            if not (part and story_ref(item["body"])[2])
        ]
        story, mine = story_from(body, text), criteria_in(body)[0]
        left = left_over(story, same)
        if part and not same and not left_over(story, [{"body": body}]):
            problems.append(
                f"This has every criterion, so it's `story {number}`, not part of it."
            )
        rerun = any(
            item["title"] == title and item["state"] == "open" for item in linked
        )
        if part and not rerun and not any(item in mine for item in left):
            problems.append(
                f"The other parts of story {number} already have every criterion in "
                "this one."
            )
        problems += order_problems(body, text, kept)
        stop_on(problems)
        if part and (left := [item for item in left if item not in mine]):
            print(f"Story {number} still needs another part for {', '.join(left)}.")

        waiting = waits_in(body)
        blockers = [item for item in kept if item["number"] in waiting]
        labels = {GUARDED} if guarded(self.policy, paths) else set()
        labels |= {NEEDS_OWNER} if ask else set()
        return Filing("story", title, body, labels, parent, blockers)

    def file(self, new: Filing) -> None:
        """Create an issue, or finish the one an earlier run left incomplete."""
        if self.paused():
            raise Stop("The factory is paused.")
        self.require_labels(new.labels)
        owner = self.policy.owner
        if self.apply and not same_login(self.github.request("GET", "/user"), owner):
            raise Stop(
                f"Use a token from {owner}'s account, or the gate can't use this."
            )
        item = None
        # GitHub lists pull requests here too.
        for issue in self.github.get_all("/issues?state=open"):
            if issue["title"] != new.title or not same_login(issue["user"], owner):
                continue
            same_title = f"#{issue['number']} has this title but"
            if "pull_request" in issue:
                raise Stop(f"{same_title} is a pull request.")
            if tidy(issue["body"]) != new.body:
                raise Stop(f"{same_title} different text.")
            item = issue
        content = {"title": new.title, "body": new.body}
        item = item or self.change(f"file {new.title!r}", "POST", "/issues", content)
        item = item or NOT_FILED
        try:
            self.finish(item, new)
            if self.apply:
                self.read_back(item["number"], new)
        except (Stop, GitHubError) as error:
            raise Stop(
                f"#{item['number']} isn't finished. {error} "
                "Fix that, then run the same command again."
            ) from error

    def finish(self, item: Issue, new: Filing) -> None:
        """Add whatever a filed issue is still missing."""
        number = item["number"]
        path = f"/issues/{number}"
        if not item["locked"]:
            self.change(f"#{number}: lock", "PUT", f"{path}/lock")
        for label in sorted(new.labels):
            self.set_label(item, label, True)

        # In a preview the issue doesn't exist yet, so there's nothing to look up.
        linked = ids_of(self.waits_for(number)) if number else set()
        for blocker in new.after:
            if blocker["id"] not in linked:
                self.change(
                    f"#{number}: wait for #{blocker['number']}",
                    "POST",
                    f"{path}/dependencies/blocked_by",
                    {"issue_id": blocker["id"]},
                )

        # Last, so a story its design covers always has what it waits for.
        if new.parent and item["id"] not in ids_of(self.children(new.parent)):
            self.change(
                f"#{number}: link to #{new.parent}",
                "POST",
                f"/issues/{new.parent}/sub_issues",
                {"sub_issue_id": item["id"]},
            )

    def read_back(self, number: int, new: Filing) -> None:
        """Stop if what GitHub saved isn't what was meant."""
        saved = self.github.get(f"/issues/{number}")
        wrong = []
        if saved["title"] != new.title or tidy(saved["body"]) != new.body:
            wrong.append("text")
        if not same_login(saved["user"], self.policy.owner):
            wrong.append("author")
        if not saved["locked"]:
            wrong.append("lock")
        if not new.labels <= names(saved):
            wrong.append("labels")
        if ids_of(self.waits_for(number)) != ids_of(new.after):
            wrong.append("stories it waits for")
        if new.parent and saved["id"] not in ids_of(self.children(new.parent)):
            wrong.append("parent issue")
        if wrong:
            raise Stop(f"What GitHub saved doesn't match: {', '.join(wrong)}.")

        if new.kind == "design":
            try:
                read = feature_of(saved), folders_of(saved)
            except Unclear as error:
                raise Stop(f"The gate can't use this design: it {error}.") from error
            if read != (new.parent, folders_in(new.body)):
                raise Stop("The gate reads a different feature or folders from this.")
        if new.parent:
            # Linking to the parent must not have cancelled its approval.
            self.check_parent(new.kind, new.parent, new.body)
        print(f"#{number}: read back, and it all matches")

    # Labels

    def ready_problem(self, item: Issue, approval: str | None) -> str | None:
        """Return why a story can't have factory:ready, or None if it can."""
        policy, paths = self.policy, folders_in(item["body"])
        if approval:
            return approval
        if not paths or path_problems(policy, paths) or guarded(policy, paths):
            return "It isn't only in open folders."
        if problem := self.start_problem(item):
            return problem
        if NEEDS_OWNER in names(item):
            return "It has a question for the owner."
        if not self.ready_allowed:
            return "factory/README.md doesn't let this script add factory:ready yet."
        return None

    def start_problem(self, item: Issue) -> str | None:
        """Return why nobody can start a story yet, whichever folders it uses."""
        if not same_login(item["user"], self.policy.owner) or not item["locked"]:
            return "It isn't a locked issue the owner filed."
        linked = self.waits_for(item["number"])
        if waits_in(item["body"]) - {story["number"] for story in linked}:
            return "Its Waits for names a story it isn't linked to."
        waiting = [s for s in linked if not finished(s)]
        if waiting:
            return f"It waits for #{', #'.join(str(s['number']) for s in waiting)}."
        return None

    def story_problem(
        self, item: Issue, design: Issue, linked: list[Issue]
    ) -> str | None:
        """Return how a story differs from its approved design as it is now."""
        body, text = tidy(item["body"]), tidy(design["body"])
        try:
            problems = (
                design_problems(self.policy, text)
                or self.feature_problems(text)
                or draft_problems(self.policy, "story", body)
                or design_mismatches(
                    self.policy, item["title"], body, text, folders_of(design)
                )
            )
            others = [
                other
                for other in linked
                if other["id"] != item["id"]
                and (finished(other) or other["state"] == "open")
            ]
            problems = problems or order_problems(body, text, others)
            if story_ref(body)[0] != design["number"]:
                problems.append(
                    f"It names a different design from #{design['number']}."
                )
        except Stop as error:
            problems = [str(error)]
        return f"It doesn't match its design. {problems[0]}" if problems else None

    def started(self) -> set[int]:
        """Return the issues that an open pull request in this repository closes."""
        closes = re.compile(
            r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+"
            rf"(?:{re.escape(self.github.repo)})?#(\d+)\b",
            re.IGNORECASE,
        )
        return {
            int(number)
            for pull in self.github.get_all("/pulls?state=open")
            if pull["head"]["repo"]
            and pull["head"]["repo"]["full_name"] == self.github.repo
            for number in closes.findall(pull["body"] or "")
        }

    def survey(self) -> tuple[list[tuple[Issue, str | None]], dict[int, str | None]]:
        """Return the open features and designs, and why any approval doesn't stand.

        Also return each open story, and why its design doesn't cover it. Titles find a
        design even after it loses its approval label.
        """
        approvals: list[tuple[Issue, str | None]] = []
        issues = {
            issue["id"]: issue
            for issue in self.github.get_all("/issues?state=all")
            if "pull_request" not in issue
        }
        stories: dict[int, str | None] = {
            id: "It isn't linked to a design the owner filed."
            for id, issue in issues.items()
            if is_story(issue)
        }
        approved = self.policy.labels["design_approved"]
        for issue in issues.values():
            if not same_login(issue["user"], self.policy.owner):
                continue
            problem = lapsed = None
            try:
                if issue["title"].startswith(prefix("design")) or approved in names(
                    issue
                ):
                    if self.approved_design(issue)[0] is None:
                        problem = f"Design #{issue['number']} has no feature."
                elif issue["title"].startswith(prefix("feature")):
                    self.approved_feature(issue)
                else:
                    continue
            except Stop as error:
                problem = lapsed = str(error)
            if issue["state"] == "open":
                approvals.append((issue, lapsed))
            if not issue["title"].startswith(prefix("feature")):
                linked = [
                    item
                    for item in self.children(issue["number"])
                    if item["id"] in stories
                ]
                for item in linked:
                    stories[item["id"]] = problem or self.story_problem(
                        item, issue, linked
                    )
        return approvals, {
            issues[id]["number"]: problem
            for id, problem in stories.items()
            if issues[id]["state"] == "open"
        }

    def sync(self, *, remove_only: bool = False) -> None:
        """Take factory:ready off each story that lost it, then add it where it's due.

        Only stories. The owner decides which other issues are ready.
        """
        if not remove_only and self.paused():
            print("The factory is paused, so this only removes.")
            remove_only = True
        started = self.started()
        approvals, stories = self.survey()
        ready: list[Issue] = []
        for number, approval in stories.items():
            item = self.github.get(f"/issues/{number}")
            if item["assignees"] or number in started:
                print(f"#{number}: started, so its label stays as it is")
            elif problem := self.ready_problem(item, approval):
                print(f"#{number}: not ready. {problem}")
                self.set_label(item, READY, False)
            else:
                ready.append(item)
        if remove_only:
            return
        for issue, lapsed in approvals:
            print(
                f"#{issue['number']}: "
                + (f"approval doesn't stand. {lapsed}" if lapsed else "approval stands")
            )
            self.set_label(issue, NEEDS_OWNER, lapsed is not None)
        for item in ready:
            self.set_label(item, READY, True)
        if ready and self.apply:
            # Something may have changed while this was running.
            self.sync(remove_only=True)

    # Waiting

    def waiting(self) -> None:
        """Print the approved work that nobody has picked up. This only reads.

        Prints nothing until it has read everything, so an error can't look like an
        answer.
        """
        if self.paused():
            print("The factory is paused, so start nothing.")
            return
        issues = self.github.get_all("/issues?state=all")
        start, look = [], []
        for issue in issues:
            for kind in ("feature", "design"):
                label = self.policy.labels[f"{kind}_approved"]
                if issue["state"] != "open" or label not in names(issue):
                    continue
                try:
                    if kind == "feature":
                        todo = self.feature_due(issue, issues)
                    else:
                        todo = self.design_due(issue, issues)
                except Stop as error:
                    look.append(f"Look: #{issue['number']}. {error}")
                else:
                    if todo:
                        start.append(f"Start: #{issue['number']}, {todo}.")
        print("\n".join(start + look) or "Nothing is waiting.")

    def feature_due(self, feature: Issue, issues: list[Issue]) -> str | None:
        """Return what an approved feature needs. Stop if a person should look."""
        self.approved_feature(feature)
        if not feature["title"].startswith(prefix("feature")):
            raise Stop("Its title must start with `[Feature]` to have a design.")
        designs = self.designs_of(feature["number"], issues)
        if self.has_open_design(feature["number"], designs):
            return None
        if done := [f"#{design['number']}" for design in designs if finished(design)]:
            raise Stop(
                f"Its design is finished ({', '.join(done)}), so don't design it "
                "again. Check that every criterion is met, then close it."
            )
        if designs:
            latest = max(design["number"] for design in designs)
            raise Stop(
                f"Its design #{latest} was closed without being finished. Ask the "
                "owner whether they want another."
            )
        return "design it"

    def has_open_design(self, feature: int, designs: list[Issue]) -> bool:
        """Return whether one of a feature's designs is open. Stop if several are."""
        still = [f"#{item['number']}" for item in designs if item["state"] == "open"]
        if len(still) > 1:
            raise Stop(
                f"Feature #{feature} has more than one open design: {', '.join(still)}."
            )
        return bool(still)

    def design_due(self, design: Issue, issues: list[Issue]) -> str | None:
        """Return what an approved design needs. Stop if a person should look."""
        feature = self.approved_design(design)[0]
        if feature is None:
            # It has no stories. Whoever asked for it builds it in one pull request.
            return None
        self.has_open_design(feature, self.designs_of(feature, issues))
        text = tidy(design["body"])
        if problems := design_problems(self.policy, text) or self.feature_problems(
            text
        ):
            raise Stop(f"Its stories can't be filed. {problems[0]}")

        linked = [item for item in self.children(design["number"]) if is_story(item)]
        for issue in issues:
            if (
                issue["state"] == "open"
                and "pull_request" not in issue
                and issue["title"].startswith(prefix("story"))
                and same_login(issue["user"], self.policy.owner)
                and issue["id"] not in ids_of(linked)
                and names_design(issue, design["number"])
            ):
                raise Stop(
                    f"Story #{issue['number']} names it but isn't linked to it. Run "
                    "`file story` again with that story's text."
                )
        unfinished = [item for item in linked if item["state"] == "open"]
        done = [item for item in linked if finished(item)]
        dropped = [item for item in linked if item not in unfinished + done]
        filed, due = by_story(unfinished + done), []
        for story in stories_in(text)[0]:
            items = filed.get(story.number, [])
            left = left_over(story, items)
            if not left:
                continue
            if closed := by_story(dropped).get(story.number):
                raise Stop(
                    f"Story {story.number} was closed without being finished "
                    f"(#{closed[-1]['number']}). Ask the owner whether to file it "
                    "again."
                )
            if not all(story_ref(item["body"])[2] for item in items):
                raise Stop(f"Story {story.number} was filed without {', '.join(left)}.")
            due.append(f"{'another part of ' if items else ''}story {story.number}")
        if not due and not unfinished:
            raise Stop(
                "Every story is finished. Check that every criterion is met, then close "
                "it and its feature."
            )

        # The same limit as story_filing().
        due = due[: max(0, 2 - len(unfinished))]
        steps = [f"file {' and '.join(due)}"] if due else []
        try:
            first = self.start_first(design, unfinished + done)
        except Stop:
            if not due:
                raise
            # The next check says this, once those are filed.
            first = None
        if "story 1" in due:
            first = "story 1"
        if first:
            steps.append(f"start {first}")
        return ", then ".join(steps) or None

    def start_first(self, design: Issue, stories: list[Issue]) -> str | None:
        """Return the first story if it's filed but hasn't started.

        Pass every open or finished story of the design.
        """
        first = by_story(stories).get(1, [])
        if not first or any(finished(item) for item in first):
            return None
        if self.started() & {item["number"] for item in first}:
            return None
        story = min(first, key=lambda item: int(item["number"]))
        if NEEDS_OWNER in names(story):
            return None
        for item in first:
            if item["assignees"]:
                raise Stop(
                    f"Its first story, #{item['number']}, is assigned but has no pull "
                    "request yet. Check that a session is working on it."
                )
        # start_problem() needs a Waits for that story_problem() has checked.
        problem = self.story_problem(story, design, stories)
        if problem := problem or self.start_problem(story):
            raise Stop(f"Its first story, #{story['number']}, can't start. {problem}")
        return f"#{story['number']}, its first story"


def read_arguments(arguments: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check a draft without using GitHub")
    file = commands.add_parser("file", help="check a draft against GitHub and file it")
    for command in (check, file):
        command.add_argument("kind", choices=HEADINGS)
        command.add_argument("draft", type=Path)
    file.add_argument("--ask", action="store_true", help="the story has a question")
    sync = commands.add_parser("sync", help="update factory:ready on every story")
    sync.add_argument("--remove-only", action="store_true")
    for command in (file, sync):
        command.add_argument("--apply", action="store_true")
    commands.add_parser("waiting", help="list approved work to start. Only reads")
    args = parser.parse_args(arguments)
    if args.command == "file" and args.ask and args.kind != "story":
        parser.error("--ask is only for stories. The others always wait for the owner.")
    return args


def run(args: argparse.Namespace) -> None:
    policy = Policy.load()
    draft = args.draft.read_text(encoding="utf-8") if "draft" in args else ""
    if args.command == "check":
        stop_on(draft_problems(policy, args.kind, read_draft(args.kind, draft)[1]))
        print("The draft passes. Now go through the checklist in SKILL.md.")
        return
    guide = (ROOT / "factory" / "README.md").read_text(encoding="utf-8")
    apply = "apply" in args and args.apply
    issues = Issues(GitHub.from_environment(), policy, guide, apply=apply)
    if args.command == "waiting":
        issues.waiting()
    elif args.command == "sync":
        issues.sync(remove_only=args.remove_only)
    else:
        issues.file_draft(args.kind, draft, ask=args.ask)


def main(arguments: list[str] | None = None) -> int:
    try:
        run(read_arguments(arguments))
    except (OSError, Stop, GitHubError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
