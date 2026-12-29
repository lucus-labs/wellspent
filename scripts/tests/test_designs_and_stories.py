import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

from factory.approved_text import feature_of, folders_of
from factory.policy import Policy
from factory.tests.fakes import OWNER, REPO, FakeGitHub, user

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / ".github/skills/designs-and-stories"
FORMS = ROOT / ".github/ISSUE_TEMPLATE"
GUIDE = (ROOT / "factory/README.md").read_text(encoding="utf-8")
spec = importlib.util.spec_from_file_location("issues", SKILL / "issues.py")
assert spec and spec.loader
issues = importlib.util.module_from_spec(spec)
sys.modules["issues"] = issues
spec.loader.exec_module(issues)

POLICY = Policy.load()
FEATURE_YES, DESIGN_YES = "factory:feature-approved", "factory:design-approved"
AUTH, WEB = "src/api/app/modules/auth", "src/web/src/features/sign_ins"
EARLIER, LATER = "2026-12-27T01:00:00Z", "2026-12-27T09:00:00Z"
KINDS = ["epic", "feature", "design", "story"]
EXAMPLES = dict(
    zip(
        KINDS,
        re.findall(
            r"^```markdown\n(.*?)^```",
            (SKILL / "SKILL.md").read_text(encoding="utf-8"),
            re.MULTILINE | re.DOTALL,
        ),
        strict=True,
    )
)
FEATURE, DESIGN, STORY = (EXAMPLES[kind] for kind in KINDS[1:])
F1 = "- F1. You can see each place you're signed in and when it was last used, newest first.\n"
F2 = "- F2. The one you're using now is marked, and has no Sign out button.\n"
F3_AND_F4 = """- F3. After you sign one out, that device has to sign in again.
- F4. If signing one out fails, it stays on the list and the page says so.
"""
# The design's second story, which waits for the first.
SECOND = (
    STORY.replace(
        "# [Story] See where you're signed in", "# [Story] Sign one of them out"
    )
    .replace("#13, story 1", "#13, story 2")
    .replace(
        "you can see where you're signed in and when each was last used.",
        "you can sign one of them out.",
    )
    .replace(F1, "")
    .replace(F2, F2 + F3_AND_F4)
    .replace("- src/web/src/features/index.js\n", "")
    .replace("### Waits for\n\nNothing", "### Waits for\n\n#14")
)
ALONE = """# [Design] Update the packages

### Feature

None: this changes no behavior.

### What and why

Updates the packages.

### Acceptance criteria

**Functional**

- F1. Every check still passes.

**Non-functional**

None: nothing else changes.

### Technical design

Update the lock file.

### Folders

requirements.lock

### Risks

A package could behave differently.

### Tests

The existing ones.

### Checks CI can't do

None.

### How to undo it

Revert it.

### UX review

None of these
"""


def opened(draft: str) -> str:
    """Return a draft that needs no guarded folders."""
    draft = draft.replace(f"{AUTH}, ", "").replace(f"- {AUTH}\n", "")
    return draft.replace(AUTH, "src/web/src/features")


class Fake(FakeGitHub):
    """GitHub with the parts this script uses, which keeps what it's sent."""

    def __init__(self) -> None:
        super().__init__()
        self.known = {*issues.LABELS, FEATURE_YES, DESIGN_YES}
        self.changes: list[str] = []
        self.login = OWNER

    def request(self, method: str, path: str, body: Any = None) -> Any:
        short = path.removeprefix(f"/repos/{REPO}")
        if path == "/user":
            return user(self.login)
        if method == "GET" and short.startswith("/labels"):
            return [{"name": name} for name in self.known]
        if method == "GET" or path == "/graphql" or (self.failing or "?") in path:
            return super().request(method, path, body)

        self.changes.append(f"{method} {short}")
        if short == "/issues":
            return self.shown(self.add_issue(max(self.issues, default=0) + 1, **body))
        number, action = int(short.split("/")[2]), short.split("/", 3)[3]
        issue, by_id = self.issues[number], {i["id"]: i for i in self.issues.values()}
        if action == "lock":
            issue["locked"] = True
        elif action == "labels":
            issue["labels"] += [{"name": name} for name in body["labels"]]
        elif action.startswith("labels/"):
            gone = action.removeprefix("labels/")
            issue["labels"] = [i for i in issue["labels"] if i["name"] != gone]
        elif action == "sub_issues":
            self.sub_issues.setdefault(number, []).append(by_id[body["sub_issue_id"]])
        elif action == "dependencies/blocked_by":
            self.blocked_by.setdefault(number, []).append(by_id[body["issue_id"]])
        else:
            raise AssertionError(f"The script shouldn't send {method} {short}.")
        return None

    def labels(self, number: int) -> set[str]:
        return {label["name"] for label in self.issues[number]["labels"]}

    def add_draft(self, number: int, kind: str, draft: str, *labels: str) -> None:
        title, body = issues.read_draft(kind, draft)
        self.add_issue(number, *labels, title=title, body=body, locked=True)

    def add_story(
        self, number: int, *labels: str, draft: str = STORY, **changes: Any
    ) -> dict[str, Any]:
        self.add_draft(number, "story", draft, *labels)
        self.issues[number] |= changes
        self.sub_issues.setdefault(13, []).append(self.issues[number])
        return self.issues[number]


def session(github: Fake, *, apply: bool = True, guide: str = GUIDE) -> Any:
    return issues.Issues(github, POLICY, guide, apply=apply)


def problems_with(kind: str, draft: str) -> str:
    _, body = issues.read_draft(kind, draft)
    return "\n".join(issues.draft_problems(POLICY, kind, body))


def approved(design: str) -> Fake:
    """GitHub with an epic, an approved feature and an approved design under it."""
    fake = Fake()
    fake.add_draft(11, "epic", EXAMPLES["epic"])
    fake.add_draft(12, "feature", FEATURE, FEATURE_YES)
    fake.events[12][0]["created_at"] = EARLIER
    fake.add_draft(13, "design", design, DESIGN_YES)
    fake.sub_issues = {11: [fake.issues[12]], 12: [fake.issues[13]], 13: []}
    return fake


@pytest.fixture
def github() -> Fake:
    return approved(DESIGN)


@pytest.fixture
def open_github() -> Fake:
    """GitHub with a design whose stories the picker can take."""
    return approved(opened(DESIGN))


def add_open_story(github: Fake, number: int, *labels: str, **changes: Any) -> Any:
    return github.add_story(number, *labels, draft=opened(STORY), **changes)


# Drafts


@pytest.mark.parametrize("kind", KINDS)
def test_the_skills_own_examples_pass(tmp_path: Path, kind: str) -> None:
    draft = tmp_path / "draft.md"
    draft.write_text(EXAMPLES[kind], encoding="utf-8")
    assert issues.main(["check", kind, str(draft)]) == 0


@pytest.mark.parametrize("kind", KINDS)
def test_headings_match_the_issue_form(kind: str) -> None:
    form = yaml.safe_load((FORMS / f"{kind}.yml").read_text(encoding="utf-8"))
    fields = [item for item in form["body"] if item["type"] != "markdown"]
    assert [item["attributes"]["label"] for item in fields] == issues.HEADINGS[kind]
    assert form["title"] == issues.prefix(kind)
    options = [
        item["attributes"]["options"] for item in fields if item["type"] == "dropdown"
    ]
    asks_ux = "UX review" in issues.HEADINGS[kind]
    assert options == ([issues.UX_OPTIONS] if asks_ux else [])


def test_a_part_left_empty_in_a_form_counts_as_missing() -> None:
    """GitHub writes "_No response_" for those."""
    form = ALONE.replace(
        "### Technical", "### Stories\n\n_No response_\n\n### Technical"
    )
    assert problems_with("design", form) == problems_with("design", ALONE) == ""
    empty = FEATURE.replace("None\n", "_No response_\n")
    assert "Open decisions is empty" in problems_with("feature", empty)


@pytest.mark.parametrize("kind", KINDS)
def test_missing_headings_are_refused(kind: str) -> None:
    for name in issues.HEADINGS[kind]:
        draft = EXAMPLES[kind].replace(f"### {name}\n", "", 1)
        assert "Use exactly these ### headings" in problems_with(kind, draft), name


@pytest.mark.parametrize("draft", ["No title", "# ", "# [Story] X", "# [Design]"])
def test_a_draft_needs_its_own_kind_of_title(draft: str) -> None:
    with pytest.raises(issues.Stop, match="Start with a title"):
        issues.read_draft("design", draft)


@pytest.mark.parametrize(
    ("kind", "old", "new", "problem"),
    [
        ("feature", "longer use.\n\n### Who", "use. It ends.\n\n### Who", "one sen"),
        ("feature", "#11", "Later", "Epic must be a number"),
        ("feature", "- F2. ", "- F1. ", "F1 is used twice"),
        ("feature", "- F2. ", "- ", "Write each criterion like"),
        ("feature", "**Functional**", "Functional", "Acceptance criteria needs"),
        ("feature", "Nothing new.", "<!-- hi --> x", "hidden comments"),
        ("feature", "Nothing new.", "> ### Folders", "Use exactly these"),
        ("feature", "Nothing new.", "- #### Folders\n\n", "Rename the heading"),
        (
            "design",
            "\n\n### Tech",
            "\n\nFolders\n---\n\n### Tech",
            "headings only with",
        ),
        ("design", "\n\n### Tech", "\n\n<h3>Folders</h3>\n\n### Tech", "headings only"),
        ("design", f"\n\n{AUTH}\n", f"\n\n    {AUTH}\n", "no spaces before it"),
        ("design", f"\n\n{AUTH}\n", f"\n\n{AUTH}\nsrc/_shared_/x\n", "one path on its"),
        (
            "design",
            f"\n\n{AUTH}\n",
            f"\n\n{AUTH}\nwww.example.com\n",
            "one path on its",
        ),
        (
            "design",
            "**Criteria:** F2, F3, F4, N1",
            "**Criteria:** N1",
            "needs at least one",
        ),
        ("design", "#12", "#12 and #15", "Feature must be a number"),
        ("design", f"\n\n{AUTH}\n", f"\n\n{AUTH}\n{WEB}\n", "mixes guarded and open"),
        ("design", f"\n\n{AUTH}\n", f"\n\n{AUTH}\nscripts\n", "No story uses `scrip"),
        ("design", f"\n\n{AUTH}\n", "\n\nscripts\n", f"needs `{AUTH}`"),
        ("design", f"\n\n{AUTH}\n", f"\n\n```\n{AUTH}\n```\n", "one path on its own"),
        ("design", f"\n\n{AUTH}\n", f"\n\n{AUTH}/*\n", "one path on its own"),
        ("design", f"{AUTH}, ", "factory/gate.py, ", "Tier 3"),
        ("design", f"{AUTH}, ", "../secrets, ", "isn't a plain path"),
        ("design", "#### 2. ", "#### 3. ", "numbered in order"),
        ("design", "- **Waits for:** story 1\n", "", "Story 2 needs its outcome"),
        ("design", "for:** story 1", "for:** story 2", "only wait for an earlier"),
        ("design", "**Criteria:** F2, F3", "**Criteria:** F2, F9", "lists F9"),
        ("design", "**Criteria:** F2, F3", "**Criteria:** F2", "No story has F3"),
        ("design", "After this merges, you can sign", "Add a table", "must start with"),
        ("design", "### Technical", "#### Folders\n\n### Technical", "Rename the head"),
        ("story", "After this merges, you can", "Someone can", "must start with"),
        ("story", "#13, story 1", "#13", "which story this is"),
        ("story", "Nothing\n", "The first one\n", "Waits for must be"),
        ("story", f"- {AUTH}", "- factory", "Tier 3"),
        ("story", "Navigation\n", "None of these, Navigation\n", "goes on its own"),
        ("story", "Navigation\n", "Colours\n", "UX review must be"),
    ],
)
def test_broken_rules_are_named(kind: str, old: str, new: str, problem: str) -> None:
    assert old in EXAMPLES[kind]
    assert problem in problems_with(kind, EXAMPLES[kind].replace(old, new))


def test_an_empty_list_of_functional_criteria_is_refused() -> None:
    draft = re.sub(r"(?m)^- F\d+\. .*$", "", FEATURE)
    assert "The Functional list is empty" in problems_with("feature", draft)


def test_a_story_needs_both_kinds_of_criteria_or_a_reason() -> None:
    start, rest = STORY.split("**Non-functional**\n\n")
    after = rest[rest.index("### Technical design") :]
    for text, passes in (
        ("", False),
        ("None\n\n", False),
        ("None: this only changes wording.\n\n", True),
        ("None: this only changes wording.\n\n- N9. It's fast.\n\n", False),
        ("None: this only changes wording.\nN9. It's fast.\n\n", False),
        ("None: this only changes the wording\n(F3) asks for.\n\n", True),
        ("None: this only changes the wording\nF3. asks for.\n\n", False),
        ("- N9. It's fast.\n  N8. It's small.\n\n", False),
    ):
        problems = problems_with("story", f"{start}**Non-functional**\n\n{text}{after}")
        assert (problems == "") == passes, text
    assert "Acceptance criteria" in problems_with("story", start + after)


@pytest.mark.parametrize(
    "line",
    [
        "N9 It's fast.",
        "N9 - It's fast.",
        "  N9 It's fast.",
        "- N9 It's fast.",
        "**N9** It's fast.",
        "_N9_ It's fast.",
        "(N9) It's fast.",
        "> N9 It's fast.",
        "> 1. N9 It's fast.",
        "| N9 | It's fast. |",
    ],
)
def test_a_criterion_cant_hide_under_none(line: str) -> None:
    start, rest = STORY.split("**Non-functional**\n\n")
    after = rest[rest.index("### Technical design") :]
    reason = f"None: this only changes wording.\n{line}\n\n"
    draft = f"{start}**Non-functional**\n\n{reason}{after}"
    assert "Write each criterion like" in problems_with("story", draft)


@pytest.mark.parametrize(
    ("folders", "leaves_nothing"),
    [
        ("src/api/app/modules/migrations", True),
        ("src/api/app/features/debts", True),
        ("src/engine", True),
        ("src/taxdata/2027", True),
        ("src/api\n- src/web/src/features/debts/debts.test.js", True),
        ("src/api\n- src/web/package.json", True),
        ("src/api/Dockerfile\n- src/api/app", True),
        ("src/api/Dockerfile", False),
        ("src/web/src/features/debts", False),
        ("src/api/app/features/debts\n- src/web/src/features/debts", False),
        ("docs", False),
    ],
)
def test_a_story_must_leave_something_to_try(
    folders: str, leaves_nothing: bool
) -> None:
    start, rest = STORY.split("### Folders\n\n")
    after = rest[rest.index("### Waits for") :]
    draft = f"{start}### Folders\n\n- {folders}\n\n{after}"
    assert ("but no screen" in problems_with("story", draft)) == leaves_nothing
    prepares = draft.replace(
        "After this merges, you can see", "This only prepares for story 2: it adds"
    )
    assert problems_with("story", prepares) == ""


def test_only_one_story_can_just_prepare_and_only_for_a_later_one() -> None:
    first = DESIGN.replace(
        "After this merges, you can see", "This only prepares for story 2: see"
    )
    assert problems_with("design", first) == ""
    both = first.replace(
        "After this merges, you can sign", "This only prepares for story 1: sign"
    )
    assert "Only one story" in problems_with("design", both)
    assert "Story 2 must prepare for a later" in problems_with("design", both)


@pytest.mark.parametrize("count", range(6))
def test_a_design_with_a_feature_has_two_to_four_stories(count: int) -> None:
    before, _, rest = DESIGN.partition("#### 1. ")
    after = rest[rest.index("### Technical design") :]
    stories = "".join(
        f"#### {number}. Story\n\nAfter this merges, you can do part {number}.\n\n"
        "- **Criteria:** F1, F2, F3, F4, N1, N2, N3\n"
        f"- **Folders:** {AUTH}, {WEB}\n"
        "- **Waits for:** Nothing\n"
        "- **Technical design:** A page.\n\n"
        for number in range(1, count + 1)
    )
    found = problems_with("design", before + stories + after)
    assert (found == "") == (count in (2, 3, 4))
    assert ("two to four stories" in found) == (count not in (2, 3, 4))


def test_a_design_without_a_feature_has_criteria_but_no_stories() -> None:
    stories = DESIGN[DESIGN.index("### Stories") : DESIGN.index("### Technical design")]
    draft = ALONE.replace("### Technical", f"{stories}### Technical")
    assert "has no stories" in problems_with("design", draft)
    draft = ALONE.replace("requirements.lock", "docs")
    assert "needs no design" in problems_with("design", draft)
    draft = ALONE.replace("- F1. Every check still passes.", "It works.")
    assert "Write each criterion like" in problems_with("design", draft)


# Filing


def test_nothing_is_sent_without_apply(github: Fake, open_github: Fake) -> None:
    preview = session(github, apply=False)
    preview.file_draft("story", STORY)
    github.issues[13]["state"] = "closed"
    for kind in KINDS[:3]:
        preview.file_draft(kind, EXAMPLES[kind].replace("] ", "] Then ", 1))
    add_open_story(open_github, 14)
    add_open_story(open_github, 15, "factory:ready", "factory:needs-owner")
    session(open_github, apply=False).sync()
    assert github.changes == open_github.changes == []


def test_filing_each_kind() -> None:
    """File all four, in order, with the owner approving two of them in between."""
    github = Fake()
    github.add_issue(10)
    for number, kind in enumerate(KINDS, 11):
        session(github).file_draft(kind, EXAMPLES[kind])
        filed = github.issues[number]
        assert (filed["title"], filed["body"]) == issues.read_draft(
            kind, EXAMPLES[kind]
        )
        assert filed["title"].startswith(f"[{kind.capitalize()}] ") and filed["locked"]
        if number > 11:
            assert github.sub_issues[number - 1] == [filed]
        if kind in ("feature", "design"):
            assert github.labels(number) == {"factory:needs-owner"}
            label = {"feature": FEATURE_YES, "design": DESIGN_YES}[kind]
            filed["labels"].append({"name": label})
            at = EARLIER if kind == "feature" else LATER
            github.events[number] = [github.event("labeled", at, label=label)]
    assert github.labels(11) == set()
    assert github.labels(14) == {"factory:guarded"}
    design = github.shown(github.issues[13])
    assert (feature_of(design), folders_of(design)) == (12, [AUTH])


def test_a_design_without_a_feature_is_filed_on_its_own() -> None:
    github = Fake()
    session(github).file_draft("design", ALONE)
    assert github.issues[1]["locked"] and github.sub_issues == {}
    assert github.labels(1) == {"factory:needs-owner"}


def test_filing_the_next_story_links_it_and_isnt_repeated(github: Fake) -> None:
    github.add_story(14)
    session(github).file_draft("story", SECOND, ask=True)
    assert github.labels(15) == {"factory:guarded", "factory:needs-owner"}
    assert [item["number"] for item in github.sub_issues[13]] == [14, 15]
    assert [item["number"] for item in github.blocked_by[15]] == [14]
    sent = len(github.changes)
    session(github).file_draft("story", SECOND, ask=True)
    assert len(github.changes) == sent, "Running it again must not file it twice."


@pytest.mark.parametrize(
    ("kind", "parent"), [("feature", 11), ("design", 12), ("story", 13)]
)
def test_an_unfinished_filing_can_be_finished(
    github: Fake, kind: str, parent: int
) -> None:
    linked = list(github.sub_issues[parent])
    title, body = issues.read_draft(kind, EXAMPLES[kind].replace("] ", "] Then ", 1))
    new = issues.Filing(kind, title, body, parent=parent)
    github.failing = f"/{parent}/sub_issues"
    with pytest.raises(issues.Stop, match="#14 isn't finished"):
        session(github).file(new)
    github.failing = None
    session(github).file(new)
    assert github.sub_issues[parent] == [*linked, github.issues[14]]
    assert len(github.issues) == 4


def test_a_design_can_be_finished_after_filing_it_stopped(github: Fake) -> None:
    github.sub_issues[12] = []
    session(github).file_draft("design", DESIGN)
    assert github.sub_issues[12] == [github.issues[13]]
    assert len(github.issues) == 3


@pytest.mark.parametrize(
    ("kind", "old", "new", "problem"),
    [
        ("design", F2, "- F2. The one you're using is marked.\n", "rewords F2"),
        ("design", F2, "", "leaves out F2 from the feature"),
        ("design", F2, f"{F2}- F5. You can name them.\n", "This adds F5"),
        ("story", F2, "- F2. The one you're using is marked.\n", "rewords F2"),
        ("story", F2, "", "leaves out F2 from the design"),
        ("story", F2, f"{F2}- F5. You can name them.\n", "doesn't give F5"),
        ("story", F2, F2 + F3_AND_F4, "doesn't give F3 to story 1"),
        ("story", "# [Story] See", "# [Story] Look", "calls this story `See"),
        ("story", "you can see where", "you can find where", "outcome for this is"),
        ("story", f"- {WEB}", f"- {WEB}\n- docs", "doesn't give `docs`"),
        ("story", "Nothing\n", "#99\n", "can only name other stories of its design"),
        ("story", "story 1", "story 3", "has no story 3"),
        ("story", "#13, story", "#13, part of story", "not part of it"),
    ],
)
def test_nothing_that_differs_from_its_parent_is_filed(
    github: Fake, kind: str, old: str, new: str, problem: str
) -> None:
    assert old in EXAMPLES[kind]
    draft = EXAMPLES[kind].replace(old, new)
    # Give every criterion to both stories, so the only thing wrong is the difference.
    listed = issues.criteria_in(issues.read_draft(kind, draft)[1])[0]
    draft = re.sub(r"(\*\*Criteria:\*\*) .+", rf"\1 {', '.join(listed)}", draft)
    with pytest.raises(issues.Stop, match=re.escape(problem)):
        session(github).file_draft(kind, draft)
    assert github.changes == []


def test_a_story_waits_for_what_the_design_says(github: Fake) -> None:
    github.add_story(14)
    with pytest.raises(issues.Stop, match="says this waits for story 1"):
        session(github).file_draft("story", SECOND.replace("#14", "Nothing"))
    github.issues[14] |= {"state": "closed", "state_reason": "not_planned"}
    with pytest.raises(issues.Stop, match="open or finished"):
        session(github).file_draft("story", SECOND)
    assert github.changes == []


def test_a_story_can_be_split_but_not_filed_twice(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    part = STORY.replace("#13, story 1", "#13, part of story 1").replace(F1, "")
    session(github).file_draft("story", part.replace("] See", "] Mark"))
    assert "Story 1 still needs another part for F1." in capsys.readouterr().out
    with pytest.raises(issues.Stop, match="Story 1 is already filed as #14"):
        session(github).file_draft("story", STORY)
    with pytest.raises(issues.Stop, match="already have every criterion"):
        session(github).file_draft("story", part.replace("] See", "] Mark again"))
    rest = part.replace(F2, F1).replace("Nothing\n", "#14\n")
    session(github).file_draft("story", rest.replace("] See", "] List"))
    assert "still needs" not in capsys.readouterr().out
    assert [item["number"] for item in github.sub_issues[13]] == [14, 15]


def test_a_story_waits_for_every_part_of_an_earlier_one(github: Fake) -> None:
    done = {"state": "closed", "state_reason": "completed"}
    part = STORY.replace("#13, story 1", "#13, part of story 1")
    github.add_story(14, draft=part.replace(F1, ""), **done)
    with pytest.raises(issues.Stop, match="Story 1 still needs another part for F1"):
        session(github).file_draft("story", SECOND)
    github.add_story(15, draft=part.replace(F2, ""))
    with pytest.raises(issues.Stop, match="must also wait for #15, part of story 1"):
        session(github).file_draft("story", SECOND)
    assert github.changes == []
    session(github).file_draft("story", SECOND.replace("#14", "#14, #15"))
    assert [item["number"] for item in github.blocked_by[16]] == [14, 15]


def test_a_part_can_take_the_last_criterion_with_one_already_covered(
    github: Fake,
) -> None:
    part = STORY.replace("#13, story 1", "#13, part of story 1")
    n2 = "- N2. You can do all of this with only a keyboard.\n"
    assert n2 in part
    session(github).file_draft("story", part.replace(n2, ""))
    session(github).file_draft("story", part.replace(F1, "").replace("] See", "] Use"))
    waits = SECOND.replace("#14", "#14, #15")
    github.issues[14] |= {"state": "closed", "state_reason": "completed"}
    session(github).file_draft("story", waits)
    assert [item["number"] for item in github.blocked_by[16]] == [14, 15]


def test_a_story_with_one_functional_criterion_can_be_split(github: Fake) -> None:
    for number in (12, 13):
        issue = github.issues[number]
        body = issue["body"].replace(F2, "")
        issue["body"] = body.replace("F1, F2", "F1").replace("F2, F3", "F3")
    part = STORY.replace("#13, story 1", "#13, part of story 1").replace(F2, "")
    first = re.sub(r"(?m)^- N\d+\. .*\n(  .*\n)*", "", part)
    first = first.replace(
        "**Non-functional**\n", "**Non-functional**\n\nNone: later.\n"
    )
    session(github).file_draft("story", first)
    session(github).file_draft("story", part.replace("] See", "] Use"))
    # Filing the first part again changes nothing.
    changes = list(github.changes)
    session(github).file_draft("story", first)
    assert github.changes == changes
    assert [item["number"] for item in github.sub_issues[13]] == [14, 15]


def test_a_criterion_added_after_a_story_finished_needs_a_later_one(
    github: Fake,
) -> None:
    done = {"state": "closed", "state_reason": "completed"}
    github.add_story(14, draft=STORY.replace(F2, ""), **done)
    with pytest.raises(issues.Stop, match="must give it to a later story"):
        session(github).file_draft("story", SECOND)


def test_a_third_unfinished_story_is_refused(github: Fake) -> None:
    github.add_story(14)
    github.add_story(15, title="[Story] Something else")
    github.issues[15]["body"] = github.issues[15]["body"].replace("story 1", "story 3")
    with pytest.raises(issues.Stop, match="already has two unfinished stories"):
        session(github).file_draft("story", SECOND)
    assert github.changes == []
    github.issues[15] |= {"state": "closed", "state_reason": "completed"}
    session(github).file_draft("story", SECOND)


THREE_STORIES = DESIGN.replace(
    "### Technical design\n",
    """#### 3. See when each one ends

After this merges, you can see when each sign-in ends.

- **Criteria:** F1, N1
- **Folders:** src/web/src/features/sign_ins
- **Waits for:** story 1
- **Technical design:** Each row shows the end time.

### Technical design
""",
    1,
)


@pytest.mark.parametrize(
    ("kind", "parent", "draft"), [("design", 12, THREE_STORIES), ("story", 13, STORY)]
)
@pytest.mark.parametrize(
    "lapse", ["unlabelled", "edited", "renamed", "someone else", "closed"]
)
def test_the_parents_approval_must_stand(
    github: Fake, kind: str, parent: int, draft: str, lapse: str
) -> None:
    if lapse == "unlabelled":
        github.issues[parent]["labels"] = []
    elif lapse == "edited":
        github.edited[parent] = LATER
    elif lapse == "renamed":
        github.events[parent].append(github.event("renamed", LATER))
    elif lapse == "someone else":
        github.issues[parent]["user"] = user("someone")
    else:
        github.issues[parent]["state"] = "closed"
    with pytest.raises(issues.Stop, match=f"#{parent}"):
        session(github).file_draft(kind, draft)
    assert github.changes == []


def test_a_larger_design_is_filed_once_its_feature_is_approved(github: Fake) -> None:
    github.issues[13]["state"] = "closed"
    session(github).file_draft("design", THREE_STORIES.replace("] Sign", "] Then sign"))
    assert github.issues[14] in github.sub_issues[12]


def test_a_small_features_design_doesnt_wait_for_approval(github: Fake) -> None:
    draft = DESIGN.replace("] Sign", "] Then sign")
    github.issues[13]["state"] = "closed"
    feature = github.issues[12]
    feature["labels"] = []
    decided = feature["body"]
    feature["body"] = decided.removesuffix("None") + "Show where each device is?"
    with pytest.raises(issues.Stop, match="Only a small feature's design"):
        session(github).file_draft("design", draft)
    feature["body"] = decided
    with pytest.raises(issues.Stop, match="Only a small feature's design"):
        session(github).file_draft("design", THREE_STORIES)
    assert github.changes == []

    session(github).file_draft("design", draft)
    assert github.labels(14) == {"factory:needs-owner"}
    assert github.issues[14] in github.sub_issues[12]
    with pytest.raises(issues.Stop, match="#14 doesn't have"):
        session(github).file_draft("story", STORY.replace("#13", "#14"))


@pytest.mark.parametrize("found_by", ["text", "link"])
def test_a_second_open_design_for_a_feature_is_refused(
    github: Fake, found_by: str
) -> None:
    if found_by == "text":
        github.sub_issues[12] = []
        github.issues[13]["title"] = "Sign out a device"
    else:
        github.issues[13]["body"] = "### Feature\n\nThe one about devices"
    draft = DESIGN.replace("] Sign", "] Then sign")
    with pytest.raises(issues.Stop, match="#12 already has an open design, #13"):
        session(github).file_draft("design", draft)
    assert github.changes == []

    # Anyone can name a feature in an issue, so only the owner's designs count.
    github.issues[13]["user"] = user("stranger")
    session(github).file_draft("design", draft)
    assert github.issues[14] in github.sub_issues[12]


@pytest.mark.parametrize(
    "changes",
    [
        {"user": user("someone")},
        {"state": "closed"},
        {"title": "X"},
        {"pull_request": {}},
    ],
)
def test_a_design_goes_under_an_open_feature_the_owner_filed(
    github: Fake, changes: dict[str, Any]
) -> None:
    github.issues[12] |= changes
    with pytest.raises(issues.Stop, match="#12 isn't an open feature"):
        session(github).file_draft("design", DESIGN)
    assert github.changes == []


def test_a_story_needs_its_feature_approved_first(github: Fake) -> None:
    github.events[12][0]["created_at"] = LATER
    with pytest.raises(issues.Stop, match="#12 wasn't approved before design #13"):
        session(github).file_draft("story", STORY)
    github.issues[12]["labels"] = []
    with pytest.raises(issues.Stop, match="Feature #12 doesn't have"):
        session(github).file_draft("story", STORY)
    assert github.changes == []


def test_a_feature_goes_under_an_open_epic_the_owner_filed(github: Fake) -> None:
    draft = FEATURE.replace("] Sign", "] Then sign")
    for changes in ({"user": user("someone")}, {"state": "closed"}, {"title": "X"}):
        github.add_draft(11, "epic", EXAMPLES["epic"])
        github.issues[11] |= changes
        with pytest.raises(issues.Stop, match="#11 isn't an open epic"):
            session(github).file_draft("feature", draft)
    session(github).file_draft("feature", draft.replace("#11", "None: it's small."))
    assert github.issues[14]["title"].startswith("[Feature] Then")


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"pull_request": {}}, "#14 has this title but is a pull request"),
        ({"body": "Something else"}, "#14 has this title but different text"),
    ],
)
def test_only_the_owners_own_matching_issue_is_resumed(
    github: Fake, changes: dict[str, Any], problem: str
) -> None:
    github.add_draft(14, "story", STORY)
    github.issues[14] |= changes
    with pytest.raises(issues.Stop, match=problem):
        session(github).file_draft("story", STORY)
    assert github.changes == []


def test_an_issue_someone_else_wrote_is_ignored(github: Fake) -> None:
    github.add_draft(14, "story", STORY)
    github.issues[14]["user"] = user("someone")
    session(github).file_draft("story", STORY)
    assert github.sub_issues[13] == [github.issues[15]]


def test_nothing_is_filed_from_another_account(github: Fake) -> None:
    github.login = "someone"
    with pytest.raises(issues.Stop, match="Use a token from lucusc's account"):
        session(github).file_draft("story", STORY)
    assert github.changes == []


def test_a_design_cant_skip_a_criterion_its_feature_wrote_badly(github: Fake) -> None:
    feature = github.issues[12]
    feature["body"] = feature["body"].replace("- F2. ", "- F2: ")
    with pytest.raises(issues.Stop, match="In the feature: Write each criterion"):
        session(github).file_draft("design", DESIGN)
    with pytest.raises(issues.Stop, match="In the feature: Write each criterion"):
        session(github).file_draft("story", STORY)
    assert github.changes == []


def test_filing_stops_when_github_saved_something_else(github: Fake) -> None:
    title, body = issues.read_draft("story", STORY)
    github.add_issue(14, title=title, body=body, user=user("someone"))
    new = issues.Filing("story", title, body, {"factory:guarded"}, parent=13)
    with pytest.raises(issues.Stop, match="match: author, lock, labels, parent issue"):
        session(github).read_back(14, new)


def test_filing_stops_when_the_gate_cant_read_the_design(github: Fake) -> None:
    title, body = issues.read_draft("design", DESIGN)
    github.issues[13]["body_html"] = "<h2>Folders</h2>"
    with pytest.raises(issues.Stop, match="The gate can't use this design"):
        session(github).read_back(13, issues.Filing("design", title, body, parent=12))


def test_nothing_is_filed_or_labelled_while_paused(open_github: Fake) -> None:
    open_github.add_issue(5, "factory:paused", state="closed")
    add_open_story(open_github, 14)
    add_open_story(open_github, 15, "factory:ready", body="### Folders\nscripts")
    with pytest.raises(issues.Stop, match="paused"):
        session(open_github).file_draft("epic", EXAMPLES["epic"])
    session(open_github).sync()
    assert open_github.changes == ["DELETE /issues/15/labels/factory:ready"]


def test_only_known_labels_that_exist_can_be_added(github: Fake) -> None:
    for label in (FEATURE_YES, DESIGN_YES, "factory:paused"):
        with pytest.raises(issues.Stop, match="can't add"):
            session(github).set_label(github.add_issue(20), label, True)
    github.known.remove("factory:needs-owner")
    with pytest.raises(issues.Stop, match="create factory:needs-owner"):
        session(github).file_draft("feature", FEATURE.replace("] Sign", "] Then sign"))
    assert github.changes == []


# Labels


def test_ready_is_added_when_nothing_is_in_the_way(open_github: Fake) -> None:
    add_open_story(open_github, 15)
    open_github.blocked_by[15] = [
        add_open_story(open_github, 14, state="closed", state_reason="completed")
    ]
    session(open_github).sync()
    assert open_github.labels(15) == {"factory:ready"}
    assert open_github.labels(14) == set()


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"locked": False}, "locked issue the owner filed"),
        ({"user": user("someone")}, "locked issue the owner filed"),
        ({"body": "No folders."}, "doesn't match its design"),
        ({"title": "[Story] Something else"}, "The design calls this story"),
        ({"labels": [{"name": "factory:needs-owner"}]}, "question for the owner"),
    ],
)
def test_ready_comes_off_when_a_story_stops_qualifying(
    open_github: Fake,
    capsys: pytest.CaptureFixture[str],
    changes: dict[str, Any],
    problem: str,
) -> None:
    item = add_open_story(open_github, 14, **changes)
    item["labels"] = [*item["labels"], {"name": "factory:ready"}]
    session(open_github).sync()
    assert "factory:ready" not in open_github.labels(14)
    assert problem in capsys.readouterr().out


@pytest.mark.parametrize(
    ("state", "reason"), [("open", None), ("closed", "not_planned")]
)
def test_ready_waits_until_the_earlier_story_is_finished(
    open_github: Fake, state: str, reason: str | None
) -> None:
    add_open_story(open_github, 15)
    open_github.blocked_by[15] = [
        add_open_story(open_github, 14, state=state, state_reason=reason)
    ]
    session(open_github).sync()
    assert "factory:ready" not in open_github.labels(15)


def test_a_story_that_needs_guarded_folders_is_never_ready(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.add_story(14, "factory:ready")
    session(github).sync()
    assert "only in open folders" in capsys.readouterr().out
    assert github.changes == ["DELETE /issues/14/labels/factory:ready"]


def test_a_partly_filed_story_isnt_ready(
    open_github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    done = {"state": "closed", "state_reason": "completed"}
    add_open_story(open_github, 14, **done)
    open_github.failing = "/dependencies/blocked_by"
    with pytest.raises(issues.Stop, match="#15 isn't finished"):
        session(open_github).file_draft("story", opened(SECOND))
    open_github.failing = None
    assert open_github.sub_issues[13] == [open_github.issues[14]]
    # Even if it was linked by hand.
    open_github.sub_issues[13].append(open_github.issues[15])
    session(open_github).sync()
    assert "names a story it isn't linked to" in capsys.readouterr().out
    assert open_github.labels(15) == set()
    session(open_github).file_draft("story", opened(SECOND))
    session(open_github).sync()
    assert open_github.labels(15) == {"factory:ready"}


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        # The first story turned out to have two results, and only one was built.
        ("split", "Story 1 still needs another part for F2"),
        # The design now has an order that the filed story doesn't follow.
        ("order", "The design says this waits for story 1"),
        # The feature was approved again, but its design still has the old words.
        ("feature", "This rewords F2"),
    ],
)
def test_ready_comes_off_when_earlier_work_changed(
    open_github: Fake, capsys: pytest.CaptureFixture[str], change: str, reason: str
) -> None:
    done = {"state": "closed", "state_reason": "completed"}
    first = add_open_story(open_github, 14, **done)
    second = open_github.add_story(15, "factory:ready", draft=opened(SECOND))
    open_github.blocked_by[15] = [first]
    session(open_github).sync()
    assert open_github.changes == []
    if change == "split":
        first["body"] = (
            first["body"].replace(", story 1", ", part of story 1").replace(F2, "")
        )
    elif change == "order":
        second["body"] = second["body"].replace("#14", "Nothing")
        open_github.blocked_by[15] = []
    else:
        feature = open_github.issues[12]
        feature["body"] = feature["body"].replace("is marked", "is highlighted")
    session(open_github).sync()
    assert reason in capsys.readouterr().out
    assert open_github.changes == ["DELETE /issues/15/labels/factory:ready"]


def test_a_fix_linked_to_a_design_keeps_the_owners_label(open_github: Fake) -> None:
    title, body = "[Fix] The list jumps", "Anything."
    open_github.add_issue(14, "factory:ready", title=title, body=body)
    open_github.sub_issues[13].append(open_github.issues[14])
    session(open_github).sync()
    assert open_github.changes == []
    session(open_github).file_draft("story", opened(STORY))


def test_a_list_can_hold_only_code() -> None:
    draft = DESIGN.replace(f"\n\n{AUTH}\n", f"\n\n- `{AUTH}`\n")
    assert f"- `{AUTH}`" in draft and problems_with("design", draft) == ""
    draft = STORY.replace(f"- {AUTH}\n", f"- `{AUTH}`\n")
    assert f"- `{AUTH}`" in draft and problems_with("story", draft) == ""


@pytest.mark.parametrize(
    "line",
    ["> F5. New.", "  - [ ] F5. New.", "  - [x] F5. New.", "**F5**. New.", "F5) New."],
)
def test_a_criterion_cant_hide_in_another(line: str) -> None:
    last = re.findall(r"(?m)^- F\d+\. .*$", FEATURE)[-1]
    draft = FEATURE.replace(last, f"{last}\n{line}")
    assert "Write each criterion like" in problems_with("feature", draft)


def test_a_criterion_can_mention_another_on_its_second_line() -> None:
    draft = FEATURE.replace(
        "If signing one out fails,", "If signing one out fails\n  (F3),"
    )
    assert "(F3)" in draft and problems_with("feature", draft) == ""


def test_a_renamed_story_still_counts(
    open_github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    story = add_open_story(open_github, 14, "factory:ready")
    story["title"] = story["title"].removeprefix("[Story] ")
    with pytest.raises(issues.Stop, match="Story 1 is already filed as #14"):
        session(open_github).file_draft("story", opened(STORY))
    session(open_github).sync()
    assert "The design calls this story" in capsys.readouterr().out
    assert open_github.changes == ["DELETE /issues/14/labels/factory:ready"]


def test_a_story_renamed_with_its_design_isnt_filed_twice(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.add_story(14)
    github.add_story(15, draft=SECOND)
    github.blocked_by = {15: [github.issues[14]]}
    old, new = "See where you're signed in", "See your sign-ins"
    github.issues[13]["body"] = github.issues[13]["body"].replace(old, new)
    draft = STORY.replace(f"# [Story] {old}", f"# [Story] {new}")
    title, body = issues.read_draft("story", draft)
    github.issues[14] |= {"title": title, "body": body}
    session(github).file_draft("story", draft)
    assert "#14: read back, and it all matches" in capsys.readouterr().out
    assert "POST /issues" not in github.changes


@pytest.mark.parametrize(("kind", "number"), [("feature", 12), ("design", 13)])
@pytest.mark.parametrize("renamed", [False, True])
def test_previews_show_whether_an_approved_issue_was_changed(
    github: Fake,
    capsys: pytest.CaptureFixture[str],
    kind: str,
    number: int,
    renamed: bool,
) -> None:
    draft = EXAMPLES[kind].replace("sign-ins", "sign-ins, listed together,", 1)
    if renamed:
        draft = draft.replace("] Sign out", "] Forget", 1)
    title, body = issues.read_draft(kind, draft)
    assert body != github.issues[number]["body"]
    assert (title != github.issues[number]["title"]) == renamed

    preview = session(github, apply=False)
    if renamed and kind == "feature":
        preview.file_draft(kind, draft)
        assert f"Preview: file {title!r}\n" in capsys.readouterr().out
    else:
        with pytest.raises(issues.Stop) as stopped:
            preview.file_draft(kind, draft)
        problem = "#13 has this title but different text."
        if renamed:
            problem = "Fix these first:\n- Feature #12 already has an open design, #13."
        assert str(stopped.value) == problem.replace("#13 has", f"#{number} has")

    github.issues[number] |= {"title": title, "body": body}
    preview.file_draft(kind, draft)
    shown = capsys.readouterr().out
    assert shown == f"Preview: #{number}: add factory:needs-owner\n"
    assert github.changes == []


@pytest.mark.parametrize("kind", KINDS[1:])
def test_the_skills_command_replaces_the_title_and_text(
    tmp_path: Path, kind: str
) -> None:
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    [command] = re.findall(r"(?ms)^ +```sh\n(.*?gh issue edit.*?)^ +```", skill)
    gh = tmp_path / "gh"
    gh.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" > sent\ncat > text\n")
    gh.chmod(0o755)
    _, rest = EXAMPLES[kind].split("\n", 1)
    name = f"""{issues.prefix(kind)}Don't "run" `id`, $HOME or $(id)"""
    draft = f"# {name}\n{rest}"
    (tmp_path / "feature.md").write_text(draft, encoding="utf-8")
    path = f"{tmp_path}:/usr/bin:/bin"
    subprocess.run(
        ["/bin/sh", "-c", command], cwd=tmp_path, env={"PATH": path}, check=True
    )
    title, body = issues.read_draft(kind, draft)
    sent = (tmp_path / "sent").read_text(encoding="utf-8").splitlines()
    assert sent == ["issue", "edit", "12", "--title", title, "--body-file", "-"]
    assert issues.tidy((tmp_path / "text").read_text(encoding="utf-8")) == body


def test_an_unreadable_story_is_named(github: Fake) -> None:
    github.add_story(14)["body"] = "### Design\n\n#13 story 1"
    with pytest.raises(issues.Stop, match="Fix #14 first: Design must say"):
        session(github).file_draft("story", SECOND)


def test_an_html_heading_in_code_is_only_text() -> None:
    draft = DESIGN.replace("### Risks\n\n", "### Risks\n\nFocus moves to `<h1>`. ")
    assert problems_with("design", draft) == ""


def test_ready_comes_off_when_the_approved_design_changed(open_github: Fake) -> None:
    add_open_story(open_github, 14, "factory:ready")
    for number in (12, 13):
        issue = open_github.issues[number]
        issue["body"] = issue["body"].replace("newest first", "oldest first")
    session(open_github).sync(remove_only=True)
    assert open_github.changes == ["DELETE /issues/14/labels/factory:ready"]


def test_ready_waits_until_the_factory_guide_allows_it(open_github: Fake) -> None:
    add_open_story(open_github, 14)
    session(open_github, guide="No exception yet.").sync()
    assert open_github.changes == []


@pytest.mark.parametrize("number", [12, 13])
@pytest.mark.parametrize(
    "change", ["unlabelled", "edited", "renamed", "closed", "reopened"]
)
@pytest.mark.parametrize("remove_only", [False, True])
def test_ready_comes_off_when_an_approval_lapses(
    open_github: Fake, number: int, change: str, remove_only: bool
) -> None:
    github = open_github
    add_open_story(github, 14, "factory:ready")
    add_open_story(github, 15, "factory:ready", assignees=[user(OWNER)])
    add_open_story(github, 16, "factory:ready")
    github.add_pull(17, [], body=f"Fixes {REPO}#16")
    session(github).sync()
    assert github.changes == []
    if change == "unlabelled":
        github.issues[number]["labels"] = []
    elif change == "edited":
        github.edited[number] = LATER
    else:
        github.events[number].append(github.event(change, LATER))
    if change == "closed":
        github.issues[number]["state"] = "closed"
    session(github).sync(remove_only=remove_only)
    assert "factory:ready" not in github.labels(14)
    assert "factory:ready" in github.labels(15) & github.labels(16)


def test_sync_covers_stories_without_a_design_but_no_other_issues(
    open_github: Fake,
) -> None:
    add_open_story(open_github, 14, "factory:ready")
    open_github.sub_issues[13] = []
    open_github.add_issue(20, "factory:ready", title="[Fix] A typo", locked=True)
    open_github.add_issue(21, "factory:ready", title="A chore", locked=True)
    session(open_github).sync(remove_only=True)
    assert open_github.changes == ["DELETE /issues/14/labels/factory:ready"]


def test_sync_shows_which_issues_wait_for_the_owner(
    open_github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    open_github.issues[12]["labels"].append({"name": "factory:needs-owner"})
    open_github.edited[13] = LATER
    session(open_github).sync()
    assert open_github.labels(12) == {FEATURE_YES}
    assert open_github.labels(13) == {DESIGN_YES, "factory:needs-owner"}
    shown = capsys.readouterr().out
    assert "#12: approval stands\n" in shown
    assert "#13: approval doesn't stand. Design #13 was edited after" in shown


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("order", "Feature #12 wasn't approved before design #13."),
        ("link", "Design #13 names feature #12, but isn't a sub-issue of it."),
        ("feature", "Feature #12 was edited after it was approved."),
    ],
)
def test_sync_says_why_a_labelled_design_isnt_approved(
    open_github: Fake, capsys: pytest.CaptureFixture[str], change: str, reason: str
) -> None:
    if change == "order":
        open_github.events[12][0]["created_at"] = LATER
    elif change == "link":
        open_github.sub_issues[12] = []
    else:
        open_github.edited[12] = LATER
    session(open_github, apply=False).sync()
    assert f"#13: approval doesn't stand. {reason}" in capsys.readouterr().out


def test_sync_vouches_for_no_approval_it_cant_check(
    open_github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    open_github.issues[12]["user"] = user("stranger")
    open_github.issues[13]["state"] = "closed"
    session(open_github, apply=False).sync()
    open_github.issues[12]["user"] = user(OWNER)
    open_github.add_issue(30, "factory:paused")
    session(open_github, apply=False).sync()
    assert "approval" not in capsys.readouterr().out


def test_other_approved_designs_dont_get_in_the_way(open_github: Fake) -> None:
    github = open_github
    title, renamed = "See where you're signed in", "See which devices are signed in"
    github.add_draft(21, "feature", FEATURE.replace("] ", "] Then ", 1), FEATURE_YES)
    github.events[21][0]["created_at"] = EARLIER
    other = opened(DESIGN).replace("] ", "] Then ", 1).replace("#12", "#21")
    github.add_draft(22, "design", other.replace(title, renamed), DESIGN_YES)
    github.add_draft(23, "design", ALONE, DESIGN_YES)
    github.add_draft(24, "design", ALONE.replace("] ", "] Then ", 1), DESIGN_YES)
    github.sub_issues[11].append(github.issues[21])
    github.sub_issues[21] = [github.issues[22]]

    story = opened(STORY)
    session(github).file_draft("story", story)
    story = story.replace(title, renamed).replace("#13,", "#22,")
    session(github).file_draft("story", story)
    assert github.sub_issues[13] == [github.issues[25]]
    assert github.sub_issues[22] == [github.issues[26]]

    session(github).sync()
    assert github.labels(25) == github.labels(26) == {"factory:ready"}
    assert github.labels(12) == github.labels(21) == {FEATURE_YES}
    for number in (13, 22, 23, 24):
        assert github.labels(number) == {DESIGN_YES}

    github.edited[22] = LATER
    session(github).sync()
    assert "factory:ready" not in github.labels(26)
    assert github.labels(25) == {"factory:ready"}


# Waiting


def waiting(github: Fake, capsys: pytest.CaptureFixture[str]) -> str:
    """Return what the real command prints. Nothing it reads may change anything."""
    capsys.readouterr()
    session(github, apply=False).waiting()
    assert github.changes == []
    assert {method for method, path in github.sent if path != "/graphql"} <= {"GET"}
    return capsys.readouterr().out


def close(issue: dict[str, Any], reason: str = "completed") -> None:
    issue |= {"state": "closed", "state_reason": reason}


def test_a_feature_needs_one_design_and_only_one(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    design = github.issues.pop(13)
    github.sub_issues[12] = []
    assert waiting(github, capsys) == "Start: #12, design it.\n"

    # One that names the feature counts, even before it's linked or approved.
    design["labels"] = []
    github.issues[13] = design
    assert waiting(github, capsys) == "Nothing is waiting.\n"
    design["user"] = user("stranger")
    assert waiting(github, capsys) == "Start: #12, design it.\n"

    design["user"] = user(OWNER)
    another = DESIGN.replace("] ", "] Then ", 1)
    github.add_draft(20, "design", another, DESIGN_YES)
    says = "Look: #12. Feature #12 has more than one open design: #13, #20.\n"
    assert waiting(github, capsys).startswith(says)
    # Approving both doesn't settle which to build.
    design["labels"] = [{"name": DESIGN_YES}]
    github.sub_issues[12] = [design, github.issues[20]]
    shown = waiting(github, capsys)
    for number in (12, 13, 20):
        assert f"Look: #{number}. Feature #12 has more than one open" in shown
    assert "Start" not in shown


@pytest.mark.parametrize(
    ("reason", "says"),
    [
        ("completed", "Look: #12. Its design is finished (#13), so don't design it"),
        ("not_planned", "Look: #12. Its design #13 was closed without being finished"),
    ],
)
def test_a_feature_whose_design_closed_isnt_designed_again(
    github: Fake, capsys: pytest.CaptureFixture[str], reason: str, says: str
) -> None:
    close(github.issues[13], reason)
    shown = waiting(github, capsys)
    assert shown.startswith(says) and shown.count("\n") == 1
    close(github.issues[12], reason)
    assert waiting(github, capsys) == "Nothing is waiting.\n"


def test_a_design_needs_its_stories_filed_as_the_earlier_ones_finish(
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = approved(THREE_STORIES)
    says = "Start: #13, file story 1 and story 2, then start story 1.\n"
    assert waiting(github, capsys) == says
    first = github.add_story(14)
    says = "Start: #13, file story 2, then start #14, its first story.\n"
    assert waiting(github, capsys) == says
    second = github.add_story(15, draft=SECOND)
    assert waiting(github, capsys) == "Start: #13, start #14, its first story.\n"
    github.add_pull(17, [], body="Closes #14")
    assert waiting(github, capsys) == "Nothing is waiting.\n"
    close(first)
    assert waiting(github, capsys) == "Start: #13, file story 3.\n"
    third_draft = (
        STORY.replace("See where you're signed in", "See when each one ends")
        .replace("story 1", "story 3")
        .replace("see where you're signed in and when each was last used", "see when")
    )
    last = github.add_story(16, draft=third_draft)
    assert waiting(github, capsys) == "Nothing is waiting.\n"
    close(second)
    assert waiting(github, capsys) == "Nothing is waiting.\n"
    close(last)
    assert waiting(github, capsys).startswith("Look: #13. Every story is finished.")


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ("pull request", "Nothing is waiting."),
        ("question", "Nothing is waiting."),
        ("assigned", "Look: #13. Its first story, #14, is assigned but has no pull"),
        ("second story", "Start: #13, start #14, its first story."),
        ("unlocked", "Look: #13. Its first story, #14, can't start. It isn't a locked"),
        ("stranger", "Look: #13. Its first story, #14, can't start. It isn't a locked"),
        ("blocked", "Look: #13. Its first story, #14, can't start. It waits for #12."),
        ("reworded", "Look: #13. Its first story, #14, can't start. It doesn't match"),
        (
            "unreadable",
            "Look: #13. Its first story, #14, can't start. It doesn't match",
        ),
    ],
)
def test_a_filed_first_story_starts_once_and_only_if_it_can(
    github: Fake, capsys: pytest.CaptureFixture[str], change: str, says: str
) -> None:
    first = github.add_story(14)
    second = github.add_story(15, draft=SECOND)
    if change == "pull request":
        github.add_pull(17, [], body="Closes #14")
        first["assignees"] = [user(OWNER)]
    elif change == "question":
        first["labels"].append({"name": "factory:needs-owner"})
    elif change == "assigned":
        first["assignees"] = [user(OWNER)]
    elif change == "second story":
        second["assignees"] = [user(OWNER)]
        github.add_pull(17, [], body="Closes #15")
    elif change == "unlocked":
        first["locked"] = False
    elif change == "stranger":
        first["user"] = user("stranger")
    elif change == "blocked":
        github.blocked_by[14] = [github.issues[12]]
    elif change == "reworded":
        first["body"] = first["body"].replace("newest first", "oldest first")
    else:
        waits = "### Waits for\n\n"
        assert waits + "Nothing" in first["body"]
        first["body"] = first["body"].replace(waits + "Nothing", waits + "The first")
    shown = waiting(github, capsys)
    assert shown.startswith(says) and shown.count("\n") == 1


def test_a_story_that_was_only_partly_filed_isnt_filed_afresh(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.add_story(14)
    github.sub_issues[13] = []
    says = "Look: #13. Story #14 names it but isn't linked to it."
    assert waiting(github, capsys).startswith(says)
    github.issues[14]["user"] = user("stranger")
    says = "Start: #13, file story 1 and story 2, then start story 1.\n"
    assert waiting(github, capsys) == says


def test_a_story_that_was_dropped_isnt_filed_again_unasked(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    # It can still have the assignment from when someone was building it.
    close(github.add_story(14, assignees=[user(OWNER)]), "not_planned")
    shown = waiting(github, capsys)
    assert shown.startswith(
        "Look: #13. Story 1 was closed without being finished (#14)"
    )
    again = github.add_story(15)
    says = "Start: #13, file story 2, then start #15, its first story.\n"
    assert waiting(github, capsys) == says
    close(again)
    assert waiting(github, capsys) == "Start: #13, file story 2.\n"


def test_a_split_story_still_needs_its_other_part(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    part = STORY.replace("#13, story 1", "#13, part of story 1").replace(F2, "")
    story = github.add_story(14, draft=part, assignees=[user(OWNER)])
    says = "Start: #13, file another part of story 1.\n"
    assert waiting(github, capsys) == says
    # Not split, so the design gave it another criterion after it was filed.
    story["body"] = story["body"].replace("part of story", "story")
    assert waiting(github, capsys) == "Look: #13. Story 1 was filed without F2.\n"


@pytest.mark.parametrize("number", [12, 13])
@pytest.mark.parametrize("change", ["edited", "renamed", "someone else", "stranger"])
def test_an_approval_that_doesnt_stand_is_named(
    github: Fake, capsys: pytest.CaptureFixture[str], number: int, change: str
) -> None:
    if number == 12:
        github.issues.pop(13)
        github.sub_issues[12] = []
    label = {12: FEATURE_YES, 13: DESIGN_YES}[number]
    if change == "edited":
        github.edited[number] = LATER
    elif change == "renamed":
        github.events[number].append(github.event("renamed", LATER))
    elif change == "someone else":
        github.events[number] = [github.event("labeled", LATER, label, "someone")]
    else:
        github.issues[number]["user"] = user("stranger")
    shown = waiting(github, capsys)
    assert f"Look: #{number}. " in shown and f"Start: #{number}" not in shown

    # Without the label, it's only waiting for the owner.
    github.issues[number]["labels"] = []
    assert f"#{number}" not in waiting(github, capsys)


def test_a_design_needs_its_features_approval_and_criteria_too(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    feature = github.issues[12]
    feature["body"] = feature["body"].replace("newest first", "oldest first")
    assert "Look: #13. Its stories can't be filed. This rewords F1." in waiting(
        github, capsys
    )
    github.edited[12] = LATER
    shown = waiting(github, capsys)
    assert "Look: #13. Feature #12 was edited after it was approved." in shown
    assert "Start" not in shown


def test_one_problem_doesnt_hide_other_work(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.edited[13] = LATER
    github.add_draft(21, "feature", FEATURE.replace("] ", "] Then ", 1), FEATURE_YES)
    github.add_draft(23, "design", ALONE, DESIGN_YES)
    first, second = waiting(github, capsys).splitlines()
    assert first == "Start: #21, design it."
    assert second.startswith("Look: #13. Design #13 was edited after")


def test_nothing_starts_while_paused(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.add_issue(5, "factory:paused", state="closed")
    assert waiting(github, capsys) == "The factory is paused, so start nothing.\n"
    assert len(github.sent) == 1


@pytest.mark.parametrize(
    "failing",
    ["labels=factory:paused", "/issues?state=all&per", "/graphql", "/12/sub_issues"]
    + ["/13/events", "/13/sub_issues", "/pulls"],
)
def test_an_error_never_looks_like_nothing_waiting(
    github: Fake,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    failing: str,
) -> None:
    github.add_story(14)
    github.failing = failing
    monkeypatch.setattr(issues.GitHub, "from_environment", lambda: github)
    assert issues.main(["waiting"]) == 1
    shown = capsys.readouterr()
    assert shown.out == "" and "returned 502" in shown.err

    github.failing = None
    assert issues.main(["waiting"]) == 0
    assert capsys.readouterr().out.startswith("Start: #13")


def test_waiting_has_no_option_that_writes() -> None:
    with pytest.raises(SystemExit):
        issues.read_arguments(["waiting", "--apply"])
