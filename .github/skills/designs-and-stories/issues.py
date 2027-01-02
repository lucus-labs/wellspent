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

from factory import cord
from factory.approved_text import Unclear, feature_of, folders_of
from factory.gate import (
    NotApproved,
    Report,
    check_approval,
    check_design_issue,
    check_feature,
)
from factory.github import GitHub, GitHubError
from factory.policy import (
    Change,
    Policy,
    folders_in,
    is_plain_path,
    is_under,
    same_login,
)

Issue = dict[str, Any]

GUARDED = "factory:guarded"
NEEDS_OWNER, READY = "factory:needs-owner", "factory:ready"
LABELS = {GUARDED, NEEDS_OWNER, READY}

# These match the issue forms. A test compares them.
HEADINGS = {
    "epic": [
        "Who it's for",
        "Outcome",
        "Limits",
        "User journeys",
        "Constraints",
        "Unknowns",
        "Possible features",
    ],
    "feature": [
        "Epic",
        "Outcome",
        "What people enter and see",
        "User journeys",
        "Acceptance criteria",
        "Constraints",
        "Unknowns",
        "Not included",
        "Sources",
    ],
    "design": [
        "Feature",
        "What and why",
        "Stories",
        "Technical design",
        "Folders",
        "Risks",
        "Checks CI can't do",
        "How to undo it",
        "UX review",
    ],
    "story": [
        "Design",
        "Outcome",
        "Journey step",
        "Examples",
        "Non-functional criteria",
        "Not included",
        "Sources and reference",
        "Check",
        "When to stop",
        "Size card",
        "Technical design",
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
# A story is split when it passes any of these. Tune them here, after the pilot.
SIZE_LIMITS = {
    "functional": 5,  # functional criteria (the story's examples)
    "kinds": 2,  # kinds of non-functional criteria beyond KINDS_BY_DEFAULT
    "screen_states": 4,  # screen states beyond the normal one
    # Guarded areas touched, worked out from Folders. One is fine. Two stay together only
    # if the card says why. Three or more are split.
    "guarded_alone": 1,
    "guarded": 2,
    "blocking": 0,  # open questions that block the story
}
KINDS_OF_NFC = [
    "access",
    "privacy",
    "security",
    "speed",
    "money accuracy",
    "failure handling",
]
# Expected of any story that saves or shows data, so they don't count toward
# the limit on kinds. Only the kinds beyond these do.
KINDS_BY_DEFAULT = {"access", "privacy", "security", "failure handling"}
# Folders that count as one guarded area, whichever of them a story lists. This is the one
# place that says so. Anything else counts by feature, or by its folder.
AREA_GROUPS = {
    "calculation": ["src/engine", "src/taxdata", "tests/reference"],
    "container image": ["Dockerfile", ".dockerignore", "deploy/tests"],
}
# The size card. Each line is `- <signal>: <value>`. Only the first group is required.
# Guarded areas and layers are worked out from Folders, so a card needn't list them.
SIZE_CARD = [
    "Functional criteria",
    "Non-functional criteria",
    "Data movements",
    "Extra screen states",
    "Open questions",
    "Domain certainty",
]
SIZE_CARD_OPTIONAL = [
    "Business rules and branches",
    "New and reused",
    "Shared code changed",
    "Effects that can't be undone",
    "Dependencies",
    "Kinds of test",
    "Calibration",
    "Why guarded areas belong together",
]
SIZE_CARD_DERIVED = ["Areas and layers", "Guarded areas"]
# Added to stories by the size card and user journeys. Older stories lack them.
NEW_STORY_HEADINGS = ("Journey step", "Non-functional criteria", "Size card")
# Steps like `J1, step 2`, `J1, steps 1-3` or `J1, step 2; J2, step 1`.
JOURNEY_STEP = re.compile(
    r"J\d+, steps? \d+(?:\s*[-–,]\s*\d+)*(?:\s*;\s*J\d+, steps? \d+(?:\s*[-–,]\s*\d+)*)*"
    r"(?:\s+\S.*)?|None: \S.*",
    re.DOTALL,
)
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


def bullets(text: str) -> tuple[str, list[str]]:
    """Split a list into the text before it and its `- ` items."""
    start, *items = re.split(r"^- ", f"\n{text.strip()}", flags=re.MULTILINE)
    return start.strip(), [one_line(item) for item in items]


def parent_of(kind: str, body: str | None) -> int | None:
    """Return the issue a feature or design belongs under.

    Only a feature can say it has no epic.
    """
    name = PARENTS[kind]
    text = sections(body).get(name, "")
    if number := re.fullmatch(NUMBER, text):
        return int(number[1])
    if kind == "feature":
        if re.match(r"None: *\w", text):
            return None
        raise Stop(f"{name} must be a number, like `#12`, or `None:` and a reason.")
    raise Stop(f"{name} must be a number, like `#12`.")


def story_ref(body: str | None) -> tuple[int, int]:
    """Return a story's design and its number there."""
    match = re.fullmatch(
        rf"{NUMBER}, story ([1-9][0-9]?)", sections(body).get("Design", "")
    )
    if not match:
        raise Stop("Design must say which story this is, like `#13, story 1`.")
    return int(match[1]), int(match[2])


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
            r"(.+?)\n+- \*\*Folders:\*\* (.+)\n"
            r"- \*\*Waits for:\*\* (.+)\n- \*\*Technical design:\*\* (\S.*)",
            about.strip(),
            re.DOTALL,
        )
        if not found:
            problems.append(
                f"Story {number} needs its outcome, then `- **Folders:**`, "
                "`- **Waits for:**` and `- **Technical design:**`."
            )
            continue
        if not re.fullmatch(r"Nothing\.?|story \d+(, story \d+)*", found[3]):
            problems.append(
                f"Story {number} must wait for `Nothing`, or for `story 1`, or a list like `story 1, story 2`."
            )
        waits_for = {int(item) for item in re.findall(r"story (\d+)", found[3])}
        if any(not 0 < item < int(number) for item in waits_for):
            problems.append(f"Story {number} can only wait for an earlier story.")
        listed = "\n".join(["### Folders", *found[2].split(",")])
        stories.append(
            Story(
                int(number),
                title.strip(),
                one_line(found[1]),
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


def shape_problems(
    policy: Policy, kind: str, body: str, headings: list[str] | None = None
) -> list[str]:
    parts, wanted = sections(body), headings or HEADINGS[kind]
    problems = []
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
        parent_of("design", body)
    except Stop as error:
        return [*problems, str(error)]
    if guarded(policy, paths) not in ([], paths):
        problems.append("Folders mixes guarded and open paths. List only the guarded.")

    stories, unreadable = stories_in(body)
    if unreadable:
        return problems + unreadable
    if not stories:
        problems.append("A design has at least one story.")
    if sum(bool(PREPARES.match(story.outcome)) for story in stories) > 1:
        problems.append("Only one story in a design can just prepare for another.")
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
    return problems + [
        f"No story uses `{path}`, so take it out of the design's Folders."
        for path in paths
        if not any(is_under(item, path) for story in stories for item in story.folders)
    ]


def feature_criteria_problems(text: str) -> list[str]:
    """Check the numbered functional (F) and non-functional (N) criteria."""
    start, items = bullets(text)
    shape = "like `- F1. ...` or `- N1 (privacy). ...`"
    if text and (start or not items):
        return [f"Write each acceptance criterion {shape}."]
    problems, counts = [], {"F": 0, "N": 0}
    for item in items:
        match = re.match(r"([FN])(\d+)(?: \(([^)]+)\))?\. \S", item)
        if not match:
            problems.append(f"Write the criterion `{item[:30]}` {shape}.")
            continue
        kind, number = match[1], int(match[2])
        counts[kind] += 1
        if number != counts[kind]:
            problems.append(f"Number the {kind} criteria in order from {kind}1.")
        if kind == "N" and match[3] not in KINDS_OF_NFC:
            problems.append(f"{kind}{number} needs a kind: {', '.join(KINDS_OF_NFC)}.")
        if kind == "F" and match[3]:
            problems.append(f"F{number} is functional, so it has no kind.")
    if items and not counts["F"]:
        problems.append("Give at least one functional criterion, F1.")
    return problems


def journeys_problems(text: str) -> list[str]:
    _, items = bullets(text)
    if text and not items:
        return ["Write each user journey as `- J1. ...`, numbered in order."]
    return [
        f"Write journey {n} as `- J{n}. ...`."
        for n, item in enumerate(items, 1)
        if not re.match(rf"J{n}\. \S", item)
    ]


def story_example_problems(text: str) -> list[str]:
    if not text:
        return []
    start, items = bullets(text)
    shape = "like `- E1. Given ..., when ..., then ...`"
    problems = []
    if start or not items:
        problems.append(f"Write each example {shape}.")
    for number, item in enumerate(items, 1):
        match = re.fullmatch(rf"E{number}\. (\S.*)", item)
        if not match:
            problems.append(f"Write example {number} {shape}, numbered in order.")
        elif not re.search(r"\bgiven\b.+\bwhen\b.+\bthen\b", match[1], re.IGNORECASE):
            problems.append(f"E{number} needs Given, when and then, in that order.")
    return problems


def non_functional_kinds(text: str) -> tuple[list[str], list[str]]:
    """Return the kinds of non-functional criteria in a story, and what's wrong."""
    if text.startswith("None: ") and len(text) > 6:
        return [], []
    _, items = bullets(text)
    kinds, problems = [], []
    if not items:
        return [], [
            "Non-functional criteria is a list like `- N1 (privacy). ...`, or `None:` and why."
        ]
    for number, item in enumerate(items, 1):
        match = re.fullmatch(rf"N{number} \(([^)]+)\)\. \S.*", item)
        if not match or match[1] not in KINDS_OF_NFC:
            problems.append(
                f"Write N{number} like `- N{number} (kind). ...`, with a kind from: "
                f"{', '.join(KINDS_OF_NFC)}."
            )
        else:
            kinds.append(match[1])
    return kinds, problems


def card_values(text: str) -> tuple[dict[str, str], list[str]]:
    _, items = bullets(text)
    values = {}
    for item in items:
        name, _, value = item.partition(": ")
        values[name] = value.strip()
    known = SIZE_CARD + SIZE_CARD_OPTIONAL + SIZE_CARD_DERIVED
    if (
        len(values) != len(items)
        or not set(SIZE_CARD) <= set(values)
        or not set(values) <= set(known)
        or not all(values.values())
    ):
        return values, [
            "Size card needs these lines, each with a value: "
            + "; ".join(SIZE_CARD)
            + ". It may also have: "
            + "; ".join(SIZE_CARD_OPTIONAL)
            + ". Write each as `- <signal>: <value>`. The guarded areas and layers "
            "come from Folders."
        ]
    return values, []


def area_of(path: str) -> str:
    """Return the guarded area a path belongs to: its group, feature or folder."""
    for name, members in AREA_GROUPS.items():
        if any(is_under(path, member) for member in members):
            return name
    if found := re.search(r"/features/([^/]+)", path):
        return found[1]
    # A file counts as its folder, so two files side by side are one area.
    return path.rpartition("/")[0] if "." in path.rpartition("/")[2] else path


def derived_size(policy: Policy, body: str) -> tuple[list[str], list[str]]:
    """Return the guarded areas and the layers a story's Folders touch."""
    paths = folders_in(body)
    # A new test file is open work wherever it is, so it never makes an area. This is the
    # one place that says so, and it comes from `new_test_files` in factory/policy.json.
    counted = [p for p in paths if policy.tier_of(Change(p, "added")) != 0]
    areas = []
    # A migration belongs to the data it saves, so it isn't a separate area.
    for path in guarded(policy, [p for p in counted if "migrations" not in p]):
        area = area_of(path)
        if area not in areas:
            areas.append(area)
    layers = []
    for path in paths:
        layer = (
            "database"
            if "migrations" in path
            else "web"
            if path.startswith(SCREENS.rsplit("/", 1)[0])
            else "docs"
            if path.startswith("docs")
            else next((p.split("/")[1] for p in BACK_END if is_under(path, p)), None)
        )
        if layer and layer not in layers:
            layers.append(layer)
    return areas, layers


def first_number(text: str) -> int:
    found = re.match(r"\d+", text)
    return int(found[0]) if found else 0


def size_problems(policy: Policy, body: str) -> list[str]:
    """Return why a story is too big. The limits are in SIZE_LIMITS."""
    parts = sections(body)
    values, problems = card_values(parts.get("Size card", ""))
    if problems:
        return problems
    limits = SIZE_LIMITS
    functional = len(bullets(parts.get("Examples", ""))[1])
    kinds = (
        set(non_functional_kinds(parts.get("Non-functional criteria", ""))[0])
        - KINDS_BY_DEFAULT
    )
    if first_number(values["Functional criteria"]) != functional:
        problems.append(
            "The size card's functional criteria count must match the Examples."
        )
    # Loose on purpose: `saved 1`, `saved: 1` and `1 saved` all work.
    saved = re.search(
        r"\bsaved\W{0,3}(\d+)|(\d+)\W{0,3}saved\b",
        values["Data movements"],
        re.IGNORECASE,
    )
    blocking = re.match(r"(\d+) blocking", values["Open questions"])
    if not saved:
        problems.append(
            "Data movements must say how much is saved, like `entered 2, shown 3, read 1, "
            "saved 1`."
        )
    if not blocking:
        problems.append("Open questions must start like `0 blocking, 1 other`.")
    if problems:
        return problems
    areas, _ = derived_size(policy, body)
    together = bool(values.get("Why guarded areas belong together"))
    found = [
        (functional > limits["functional"], f"{functional} functional criteria"),
        (
            len(kinds) > limits["kinds"],
            f"{len(kinds)} kinds of non-functional criteria",
        ),
        (
            first_number(values["Extra screen states"]) > limits["screen_states"],
            f"more than {limits['screen_states']} extra screen states",
        ),
        (
            len(areas) > limits["guarded"]
            or (len(areas) > limits["guarded_alone"] and not together),
            f"{len(areas)} guarded areas ({', '.join(areas)})"
            + (
                ""
                if len(areas) > limits["guarded"]
                else " and no reason they go together"
            ),
        ),
        (int(blocking[1]) > limits["blocking"], "an open question that blocks it"),
    ]
    reasons = [why for hit, why in found if hit]
    if reasons:
        problems.append(
            "Split this story, or settle the question first: it has "
            + ", ".join(reasons)
            + ". The limits are in SIZE_LIMITS."
        )
    return problems


def is_older_story(body: str) -> bool:
    """Return whether a story was filed before it needed a journey step and size card."""
    return not any(f"### {name}" in body for name in NEW_STORY_HEADINGS)


def draft_problems(
    policy: Policy, kind: str, body: str, *, filed: bool = False
) -> list[str]:
    """Return what's wrong with a draft, without looking at any other issue.

    A story already filed without the newer parts is checked by the rules it was filed
    under, so pass filed=True for one.
    """
    if kind == "design":
        return design_problems(policy, body)
    older = filed and kind == "story" and is_older_story(body)
    problems = shape_problems(
        policy,
        kind,
        body,
        [h for h in HEADINGS[kind] if h not in NEW_STORY_HEADINGS] if older else None,
    )
    parts = sections(body)
    outcome = one_line(parts.get("Outcome", ""))
    try:
        if kind == "epic":
            problems += journeys_problems(parts.get("User journeys", ""))
        if kind == "feature":
            if not re.fullmatch(r"You can ((?!\. ).)+\.", outcome):
                problems.append("Outcome must be one sentence starting with `You can`.")
            problems += feature_criteria_problems(parts.get("Acceptance criteria", ""))
            problems += journeys_problems(parts.get("User journeys", ""))
            parent_of(kind, body)
        elif kind == "story":
            if problem := outcome_problem(outcome):
                problems.append(f"Outcome {problem}")
            prepares = bool(PREPARES.match(outcome))
            if problem := story_folder_problem(folders_in(body), prepares=prepares):
                problems.append(f"This {problem}")
            problems += story_example_problems(parts.get("Examples", ""))
            step = parts.get("Journey step", "")
            if not older and (
                not JOURNEY_STEP.fullmatch(step)
                or (step.startswith("None:") and not PREPARES.match(outcome))
            ):
                problems.append(
                    "Journey step must start like `J1, step 2`, `J1, steps 1-3` or `J1, step 2; J2, step 1`. Only a story that "
                    "starts `This only prepares for story N:` may say `None:` and why."
                )
            if not older:
                problems += non_functional_kinds(
                    parts.get("Non-functional criteria", "")
                )[1]
                if all(parts.get(n) for n in ("Examples", "Size card")):
                    problems += size_problems(policy, body)
            if parts.get("Check") and not re.search(r"`[^`\n]+`", parts["Check"]):
                problems.append("Check must give the command to run, in backticks.")
            story_ref(body)
            waits_in(body)
    except Stop as error:
        problems.append(str(error))
    return problems


def story_from(body: str, design: str) -> Story:
    number = story_ref(body)[1]
    for story in stories_in(design)[0]:
        if story.number == number:
            return story
    raise Stop(f"The design has no story {number}.")


def design_mismatches(
    policy: Policy, title: str, body: str, design: str, folders: list[str]
) -> list[str]:
    """Return how a story differs from the design that covers it."""
    story = story_from(body, design)
    outcome, paths = one_line(sections(body)["Outcome"]), folders_in(body)
    problems = []
    if title != prefix("story") + story.title:
        problems.append(f"The design calls this story `{story.title}`.")
    if outcome != story.outcome:
        problems.append(f"The design's outcome for this is: {story.outcome}")
    problems += [
        f"The design doesn't give `{path}` to story {story.number}."
        for path in paths
        if not any(is_under(path, item) for item in story.folders)
    ]
    return problems + [
        f"The design's Folders doesn't cover `{path}`. Ask the owner."
        for path in uncovered(policy, paths, folders)
    ]


def order_problems(
    body: str, design: str, others: list[Issue], elsewhere: frozenset[int] = frozenset()
) -> list[str]:
    """Return how the stories this waits for differ from the design.

    `others` are the design's other stories that are open or finished. `elsewhere` are
    stories of other designs that this one may also wait for.
    """
    waiting, due = waits_in(body), story_from(body, design).waits_for
    problems = []
    if waiting - {item["number"] for item in others} - elsewhere:
        problems.append(
            "Waits for can only name other stories of its design, or stories of other "
            "designs, that are open or finished."
        )
    given = {
        number
        for number, items in by_story(others).items()
        if waiting & {item["number"] for item in items}
    }
    if given != due:
        named = ", ".join(f"story {item}" for item in sorted(due)) or "nothing"
        problems.append(f"The design says this waits for {named}.")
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


def is_feature(issue: Issue) -> bool:
    return issue["title"].startswith(prefix("feature"))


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
        return cord.line_stop(self.github, self.policy) is not None

    def children(self, number: int) -> list[Issue]:
        return self.github.get_all(f"/issues/{number}/sub_issues")

    def other_stories(self, body: str, design: int, others: list[Issue]) -> list[Issue]:
        """Return the stories of other designs that a story's Waits for names."""
        known = {item["number"] for item in others}
        found = []
        for number in sorted(waits_in(body) - known):
            try:
                item = self.github.get(f"/issues/{number}")
            except GitHubError:
                continue
            if (
                "pull_request" not in item
                and is_story(item)
                and same_login(item["user"], self.policy.owner)
                and (finished(item) or item["state"] == "open")
                and not names_design(item, design)
            ):
                found.append(item)
        return found

    def waits_for(self, number: int) -> list[Issue]:
        return self.github.get_all(f"/issues/{number}/dependencies/blocked_by")

    def own_feature(self, feature: Issue) -> None:
        """Stop unless a feature is open and the owner filed it."""
        if feature["state"] != "open" or not same_login(
            feature["user"], self.policy.owner
        ):
            raise Stop(f"#{feature['number']} isn't an open feature the owner filed.")

    def approved_feature(self, feature: Issue) -> None:
        """Stop unless the gate would accept the owner's approval of a feature."""
        try:
            check_approval(self.github, self.policy, feature, "feature", Report())
        except NotApproved as error:
            raise Stop(str(error)) from error

    def linked_design(self, design: Issue) -> tuple[int, list[str]]:
        """Return a design's feature and folders. Stop if the gate would refuse it.

        A design needs no approval of its own. The approved feature covers it.
        """
        github, policy, report = self.github, self.policy, Report()
        number = design["number"]
        try:
            check_design_issue(github, policy, design, report)
            feature, folders = feature_of(design), folders_of(design)
            if feature is None:
                raise Stop(f"Design #{number} has no feature.")
            check_feature(github, policy, feature, design, None, report)
        except NotApproved as error:
            raise Stop(str(error)) from error
        except Unclear as error:
            raise Stop(f"Design #{number} {error}.") from error
        return feature, folders

    def check_parent(self, kind: str, number: int, body: str) -> Issue:
        """Return the parent. Stop unless this can be filed under it."""
        parent = self.github.get(f"/issues/{number}")
        if kind == "story":
            if is_feature(parent):
                self.approved_feature(parent)
                self.own_feature(parent)
            else:
                self.linked_design(parent)
            return parent
        above = PARENTS[kind].lower()
        if (
            "pull_request" in parent
            or parent["state"] != "open"
            or not parent["title"].startswith(prefix(above))
            or not same_login(parent["user"], self.policy.owner)
        ):
            raise Stop(f"#{number} isn't an open {above} the owner filed.")
        if kind == "design":
            self.approved_feature(parent)
        return parent

    # Filing

    def file_draft(self, kind: str, draft: str, *, ask: bool = False) -> None:
        title, body = read_draft(kind, draft)
        stop_on(draft_problems(self.policy, kind, body))
        if kind == "story":
            self.file(self.story_filing(title, body, ask=ask))
            return
        # An epic only sets direction, and a design is covered by its feature's approval.
        new = Filing(kind, title, body, {NEEDS_OWNER} if kind == "feature" else set())
        if kind in PARENTS and (parent := parent_of(kind, body)):
            self.check_parent(kind, parent, body)
            if kind == "design":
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
        linked = self.children(feature)

        def belongs(issue: Issue) -> bool:
            # The text still finds one after a rename, and the link if it's unreadable.
            try:
                if parent_of("design", issue["body"]) == feature:
                    return True
            except Stop:
                pass
            return issue["id"] in ids_of(linked) and issue["title"].startswith(
                prefix("design")
            )

        return [
            issue
            for issue in among
            if "pull_request" not in issue
            and same_login(issue["user"], self.policy.owner)
            and belongs(issue)
        ]

    def feature_story_filing(
        self, feature: Issue, title: str, body: str, *, ask: bool
    ) -> Filing:
        """Return a story filed straight under its feature, which has no design.

        The plan comment on the feature lists the stories, so nothing here compares
        a story with a design. Its own locked Folders say what it may touch.
        """
        parent, number = feature["number"], story_ref(body)[1]
        linked = [item for item in self.children(parent) if is_story(item)]
        others = [item for item in linked if item["title"] != title]
        kept = [
            item
            for item in linked
            if finished(item) or (item["state"] == "open" and item in others)
        ]
        problems = [
            f"Story {number} is already filed as #{item['number']}."
            for item in by_story(kept).get(number, [])
        ]
        outside = self.other_stories(body, parent, kept)
        known = {item["number"] for item in kept + outside}
        if waits_in(body) - known:
            problems.append(
                "Waits for can only name other stories of its feature, or stories of "
                "other features or designs, that are open or finished."
            )
        stop_on(problems)
        waiting = waits_in(body)
        blockers = [item for item in kept + outside if item["number"] in waiting]
        paths = folders_in(body)
        labels = {GUARDED} if guarded(self.policy, paths) else set()
        labels |= {NEEDS_OWNER} if ask else set()
        return Filing("story", title, body, labels, parent, blockers)

    def story_filing(self, title: str, body: str, *, ask: bool) -> Filing:
        parent, number = story_ref(body)
        design = self.check_parent("story", parent, body)
        if is_feature(design):
            return self.feature_story_filing(design, title, body, ask=ask)
        paths, text = folders_in(body), tidy(design["body"])
        stop_on(design_problems(self.policy, text))
        problems = design_mismatches(self.policy, title, body, text, folders_of(design))

        linked = [item for item in self.children(parent) if is_story(item)]
        others = [item for item in linked if item["title"] != title]
        # One that was closed without being finished can be filed again.
        kept = [
            item
            for item in linked
            if finished(item) or (item["state"] == "open" and item in others)
        ]
        problems += [
            f"Story {number} is already filed as #{item['number']}."
            for item in by_story(kept).get(number, [])
        ]
        outside = self.other_stories(body, parent, kept)
        problems += order_problems(
            body, text, kept, frozenset(item["number"] for item in outside)
        )
        stop_on(problems)

        waiting = waits_in(body)
        blockers = [item for item in kept + outside if item["number"] in waiting]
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
        """Return how a story differs from its design as it is now."""
        body, text = tidy(item["body"]), tidy(design["body"])
        try:
            problems = (
                design_problems(self.policy, text)
                or draft_problems(self.policy, "story", body, filed=True)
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
            outside = self.other_stories(body, design["number"], others)
            problems = problems or order_problems(
                body, text, others, frozenset(item["number"] for item in outside)
            )
            if story_ref(body)[0] != design["number"]:
                problems.append(
                    f"It names a different design from #{design['number']}."
                )
        except Stop as error:
            problems = [str(error)]
        return f"It doesn't match its design. {problems[0]}" if problems else None

    def feature_story_problem(self, item: Issue, feature: Issue) -> str | None:
        """Return how a story under a feature, with no design, doesn't hold up."""
        body = tidy(item["body"])
        try:
            problems = draft_problems(self.policy, "story", body, filed=True)
            if not problems and story_ref(body)[0] != feature["number"]:
                problems = [f"It names a different feature from #{feature['number']}."]
        except Stop as error:
            problems = [str(error)]
        return f"It doesn't hold up. {problems[0]}" if problems else None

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
        """Return the open features, and why any approval doesn't stand.

        Also return each open story, and why its design doesn't cover it.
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
        for issue in issues.values():
            if not same_login(issue["user"], self.policy.owner):
                continue
            problem = lapsed = None
            is_feature = issue["title"].startswith(prefix("feature"))
            try:
                if issue["title"].startswith(prefix("design")):
                    self.linked_design(issue)
                elif is_feature:
                    self.approved_feature(issue)
                else:
                    continue
            except Stop as error:
                problem = lapsed = str(error)
            if issue["state"] == "open" and is_feature:
                approvals.append((issue, lapsed))
            if is_feature:
                for item in self.children(issue["number"]):
                    if item["id"] in stories:
                        stories[item["id"]] = problem or self.feature_story_problem(
                            item, issue
                        )
            else:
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

    # Stopped

    def stopped(self, number: int) -> None:
        """Print whether the line or this item, or an issue above it, is stopped.

        Exits with an error if it is, so an agent can stop.
        """
        found = self.github.get(f"/issues/{number}")
        why = cord.line_stop(self.github, self.policy) or cord.stop_with_parents(
            self.github, self.policy, found
        )
        if why:
            raise Stop(f"Stopped: {why}. Stop work and post a stop report.")
        print(f"#{number} is not stopped.")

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
        label = self.policy.labels["feature_approved"]
        start, look = [], []
        for issue in issues:
            if issue["state"] != "open" or "pull_request" in issue:
                continue
            if issue["title"].startswith(prefix("design")):
                if not same_login(issue["user"], self.policy.owner):
                    continue
                due = self.design_due
            elif label in names(issue):
                due = self.feature_due
            else:
                continue
            if why := cord.stop_with_parents(self.github, self.policy, issue):
                look.append(f"Stopped: {why}. Start nothing under it.")
                continue
            try:
                todo = due(issue, issues)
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
            raise Stop("Its title must start with `[Feature]` to be planned.")
        designs = self.designs_of(feature["number"], issues)
        if not designs:
            return self.planned_feature(feature)
        if self.has_open_design(feature["number"], designs):
            return None
        if done := [f"#{design['number']}" for design in designs if finished(design)]:
            raise Stop(
                f"Its design is finished ({', '.join(done)}), so don't design it "
                "again. Check that the feature does what its examples say, then close it."
            )
        if designs:
            latest = max(design["number"] for design in designs)
            raise Stop(
                f"Its design #{latest} was closed without being finished. Ask the "
                "owner whether they want another."
            )
        return "design it"

    def planned_feature(self, feature: Issue) -> str | None:
        """Return what a feature with no design needs: a plan, then its stories."""
        linked = [item for item in self.children(feature["number"]) if is_story(item)]
        open_ones = [item for item in linked if item["state"] == "open"]
        if not linked:
            if self.has_plan(feature["number"]):
                return "file its stories from the plan comment, then start the first"
            return "plan it in one comment on the feature, then file its stories"
        if not open_ones:
            if any(finished(item) for item in linked):
                raise Stop(
                    "Every story is finished. Check that the feature does what its "
                    "examples say, then close it."
                )
            raise Stop(
                "Its stories were all closed without being finished. Ask the owner."
            )
        first = self.start_first(feature, linked)
        return f"start {first}" if first else None

    def has_plan(self, feature: int) -> bool:
        """Return whether the owner's account posted a plan comment on a feature."""
        return any(
            same_login(comment["user"], self.policy.owner)
            and comment["body"].lstrip().startswith("## Plan")
            for comment in self.github.get_all(f"/issues/{feature}/comments")
        )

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
        feature = self.linked_design(design)[0]
        self.has_open_design(feature, self.designs_of(feature, issues))
        text = tidy(design["body"])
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
            if story.number in filed:
                continue
            if closed := by_story(dropped).get(story.number):
                raise Stop(
                    f"Story {story.number} was closed without being finished "
                    f"(#{closed[-1]['number']}). Ask the owner whether to file it "
                    "again."
                )
            due.append(f"story {story.number}")
        # A design written under older rules only matters while it has stories to file.
        if due and (problems := design_problems(self.policy, text)):
            raise Stop(f"Its stories can't be filed. {problems[0]}")
        if not due and not unfinished:
            raise Stop(
                "Every story is finished. Check that the feature does what its examples "
                "say, then close the design and the feature."
            )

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
        problem = (
            self.feature_story_problem(story, design)
            if is_feature(design)
            else self.story_problem(story, design, stories)
        )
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
    stopped = commands.add_parser("stopped", help="say whether an item is stopped")
    stopped.add_argument("number", type=int, help="an issue or pull request")
    args = parser.parse_args(arguments)
    if args.command == "file" and args.ask and args.kind != "story":
        parser.error("--ask is only for stories.")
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
    elif args.command == "stopped":
        issues.stopped(args.number)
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
