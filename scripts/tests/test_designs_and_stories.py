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
E2 = re.findall(r"(?ms)^- E2\. .*?(?=\n\n|\n- E)", STORY)[0]
CARD = "### Size card\n\n"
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
    .replace("- src/web/src/features/index.js\n", "")
    .replace("### Waits for\n\nNothing", "### Waits for\n\n#14")
)


def stories_of(count: int) -> str:
    """Return a design with that many stories, none of which waits for another."""
    before, _, rest = DESIGN.partition("#### 1. ")
    after = rest[rest.index("### Technical design") :]
    stories = "".join(
        f"#### {number}. Story {number}\n\n"
        f"After this merges, you can do part {number}.\n\n"
        f"- **Folders:** {AUTH}, {WEB}\n"
        "- **Waits for:** Nothing\n"
        "- **Technical design:** A page.\n\n"
        for number in range(1, count + 1)
    )
    return before + stories + after


def without(draft: str, name: str) -> str:
    """Return the draft with that part left empty."""
    return re.sub(
        rf"(### {re.escape(name)}\n\n).*?(?=\n### )", r"\1", draft, flags=re.DOTALL
    )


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
    """GitHub with an epic, an approved feature and a design under it.

    The design has no label, because only the feature needs approval.
    """
    fake = Fake()
    fake.add_draft(11, "epic", EXAMPLES["epic"])
    fake.add_draft(12, "feature", FEATURE, FEATURE_YES)
    fake.events[12][0]["created_at"] = EARLIER
    fake.add_draft(13, "design", design)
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


def test_the_headings_are_the_new_ones() -> None:
    assert issues.HEADINGS["feature"] == [
        "Epic",
        "Outcome",
        "What people enter and see",
        "User journeys",
        "Acceptance criteria",
        "Constraints",
        "Unknowns",
        "Not included",
        "Sources",
    ]
    assert "Examples" not in issues.HEADINGS["feature"]
    assert "Tests" not in issues.HEADINGS["design"]


def test_a_part_left_empty_in_a_form_counts_as_missing() -> None:
    """GitHub writes "_No response_" for those."""
    empty = FEATURE.replace(
        "None: the sign-ins are already saved with their start and last-used times.",
        "_No response_",
    )
    assert "Sources is empty" in problems_with("feature", empty)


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
        (
            "feature",
            "no longer use.\n\n### What",
            "no longer use. It ends.\n\n### What",
            "one sen",
        ),
        ("feature", "#11", "Later", "Epic must be a number"),
        ("feature", "Naming devices", "<!-- hi --> x", "hidden comments"),
        ("feature", "Naming devices", "> ### Folders", "Use exactly these"),
        ("feature", "Naming devices", "- #### Folders\n\n", "Rename the heading"),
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
        ("design", "#12", "#12 and #15", "Feature must be a number"),
        ("design", "#12", "None: no feature.", "Feature must be a number"),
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
        ("design", "After this merges, you can sign", "Add a table", "must start with"),
        ("design", "### Technical", "#### Folders\n\n### Technical", "Rename the head"),
        ("story", "After this merges, you can", "Someone can", "must start with"),
        ("story", "#13, story 1", "#13", "which story this is"),
        ("story", "#13, story 1", "#13, part of story 1", "which story this is"),
        ("story", "### Waits for\n\nNothing", "### Waits for\n\nThe first", "must be"),
        ("story", f"- {AUTH}", "- factory", "Tier 3"),
        ("story", "Navigation\n", "None of these, Navigation\n", "goes on its own"),
        ("story", "Navigation\n", "Colours\n", "UX review must be"),
    ],
)
def test_broken_rules_are_named(kind: str, old: str, new: str, problem: str) -> None:
    assert old in EXAMPLES[kind]
    assert problem in problems_with(kind, EXAMPLES[kind].replace(old, new))


@pytest.mark.parametrize("count", [1, 2, 3, 6, 9])
def test_a_design_can_have_any_number_of_stories(count: int) -> None:
    assert problems_with("design", stories_of(count)) == ""


def test_a_design_needs_a_story() -> None:
    assert "at least one story" in problems_with("design", stories_of(0))


def test_a_story_number_can_go_past_four() -> None:
    draft = STORY.replace("#13, story 1", "#13, story 6")
    assert issues.story_ref(issues.read_draft("story", draft)[1]) == (13, 6)


def test_the_first_story_is_not_checked_for_being_thin() -> None:
    assert "skeleton" not in problems_with("design", DESIGN).lower()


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
    assert "but no screen" not in problems_with("story", prepares)


# The parts of a feature and a story


def replaced(draft: str, name: str, text: str) -> str:
    return re.sub(
        rf"(### {re.escape(name)}\n\n).*?(?=\n### )",
        lambda m: m[1] + text,
        draft,
        flags=re.DOTALL,
    )


@pytest.mark.parametrize(
    ("criteria", "problem"),
    [
        ("- F1. Sam signs out.\n- N1 (privacy). Lee's stay hidden.\n", ""),
        ("- F1. Sam signs out.\n", ""),
        ("Sam signs out.\n", "Write each acceptance criterion"),
        ("- N1 (privacy). Hidden.\n", "at least one functional"),
        ("- F1. Sam signs out.\n- N1. Hidden.\n", "N1 needs a kind"),
        ("- F1. Sam signs out.\n- N1 (taste). Hidden.\n", "N1 needs a kind"),
        ("- F1. Sam signs out.\n- F3. Lee does.\n", "Number the F criteria"),
        ("- E1. Sam signs out.\n", "Write the criterion"),
    ],
)
def test_a_feature_has_numbered_criteria(criteria: str, problem: str) -> None:
    found = problems_with("feature", replaced(FEATURE, "Acceptance criteria", criteria))
    assert (problem in found) if problem else found == ""


def test_a_feature_has_no_cap_on_criteria() -> None:
    many = "".join(f"- F{n}. Sam does thing {n}.\n" for n in range(1, 12))
    assert (
        problems_with("feature", replaced(FEATURE, "Acceptance criteria", many)) == ""
    )


def test_a_feature_needs_journeys_constraints_and_unknowns() -> None:
    for name in ("User journeys", "Constraints", "Unknowns"):
        assert f"{name} is empty." in problems_with("feature", without(FEATURE, name))
    found = problems_with("feature", replaced(FEATURE, "User journeys", "- Sam.\n"))
    assert "Write journey 1" in found


def test_an_epic_needs_journeys_constraints_and_unknowns() -> None:
    epic = EXAMPLES["epic"]
    assert problems_with("epic", epic) == ""
    for name in ("User journeys", "Constraints", "Unknowns"):
        assert f"{name} is empty." in problems_with("epic", without(epic, name))


def test_a_feature_may_say_it_has_no_sources() -> None:
    assert "None:" in FEATURE.split("### Sources")[1]
    assert problems_with("feature", FEATURE) == ""


@pytest.mark.parametrize(
    "name",
    ["Outcome", "Journey step", "Examples", "Non-functional criteria"]
    + ["Not included", "Sources and reference", "Check", "When to stop", "Size card"],
)
def test_a_story_is_not_ready_without_each_part(name: str) -> None:
    assert f"{name} is empty." in problems_with("story", without(STORY, name))


def test_a_story_check_needs_a_command_in_backticks() -> None:
    draft = STORY.replace("`./scripts/build.sh`", "the build")
    assert "Check must give the command" in problems_with("story", draft)


def with_card(draft: str, **changes: str) -> str:
    """Return the story with those size card lines changed."""
    for name, value in changes.items():
        draft = re.sub(rf"(?m)^- {name}: .*$", f"- {name}: {value}", draft)
    return draft


def test_a_story_may_have_five_functional_criteria_but_not_six() -> None:
    def extra(n: int) -> str:
        return f"\n- E{n}. Given Sam is signed out, when Sam opens Sign-ins, then Sam signs in."

    five = STORY.replace(E2, E2 + extra(3) + extra(4) + extra(5))
    five = with_card(five, **{"Functional criteria": "5"})
    assert problems_with("story", five) == ""
    six = five.replace(extra(5), extra(5) + extra(6))
    six = with_card(six, **{"Functional criteria": "6"})
    found = problems_with("story", six)
    assert "Split this story" in found and "6 functional criteria" in found


def test_the_size_card_count_must_match_the_examples() -> None:
    draft = with_card(STORY, **{"Functional criteria": "3"})
    assert "must match the Examples" in problems_with("story", draft)


def test_the_size_card_needs_its_required_signals_but_not_the_optional_ones() -> None:
    draft = re.sub(r"(?m)^- Domain certainty: .*\n", "", STORY)
    assert "Size card needs these lines" in problems_with("story", draft)
    for name in ("Calibration", "Dependencies", "Areas and layers", "Guarded areas"):
        draft = re.sub(rf"(?m)^- {name}: .*\n", "", STORY)
        assert problems_with("story", draft) == ""


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        (
            {"Extra screen states": "5 (empty, error, loading, a, b)"},
            "extra screen states",
        ),
        ({"Open questions": "1 blocking, 0 other"}, "an open question that blocks"),
    ],
)
def test_a_story_that_passes_a_limit_is_split(
    changes: dict[str, str], reason: str
) -> None:
    found = problems_with("story", with_card(STORY, **changes))
    assert "Split this story" in found and reason in found


SECOND_AREA = "src/api/app/modules/other"


def with_second_area(draft: str) -> str:
    return draft.replace(f"- {WEB}\n", f"- {WEB}\n- {SECOND_AREA}\n", 1)


def test_new_saved_data_may_cross_screen_api_and_database_in_one_story() -> None:
    draft = with_card(
        STORY, **{"Data movements": "entered 1, shown 1, read 0, saved 1"}
    )
    draft = draft.replace(
        f"- {WEB}\n", f"- {WEB}\n- src/api/app/modules/migrations/versions\n", 1
    )
    assert problems_with("story", draft) == ""


def test_two_guarded_areas_need_a_reason_and_three_are_always_split() -> None:
    draft = with_second_area(STORY)
    assert "2 guarded areas" in problems_with("story", draft)
    reason = draft.replace(
        "- Calibration:",
        "- Why guarded areas belong together: one rule spans both\n- Calibration:",
    )
    assert problems_with("story", reason) == ""
    saved = with_card(reason, **{"Data movements": "entered 1, shown 1, saved 1"})
    assert problems_with("story", saved) == ""
    third = reason.replace(f"- {WEB}\n", f"- {WEB}\n- src/api/app/modules/third\n", 1)
    assert "3 guarded areas" in problems_with("story", third)


def test_a_calculation_its_tax_data_and_reference_pack_are_one_area() -> None:
    draft = STORY.replace(
        f"- {WEB}\n",
        f"- {WEB}\n- src/engine/tax\n- src/taxdata/2026\n- tests/reference/tax\n",
        1,
    )
    areas, _ = issues.derived_size(issues.Policy.load(), draft)
    assert areas.count("calculation") == 1
    assert not {"src/engine/tax", "src/taxdata/2026"} & set(areas)


def test_a_dockerfile_dockerignore_and_image_check_are_one_area() -> None:
    draft = STORY.replace(
        f"- {WEB}\n",
        f"- {WEB}\n- Dockerfile\n- .dockerignore\n- deploy/tests/test_start.py\n",
        1,
    )
    areas, _ = issues.derived_size(issues.Policy.load(), draft)
    assert areas.count("container image") == 1
    assert ".dockerignore" not in areas


def test_files_in_one_folder_are_one_area() -> None:
    draft = STORY.replace(f"- {WEB}\n", f"- {WEB}\n- scripts/a.py\n- scripts/b.py\n", 1)
    assert "3 guarded areas" not in problems_with("story", draft)


def test_a_new_test_file_in_a_guarded_folder_is_not_a_guarded_area() -> None:
    draft = STORY.replace(
        f"- {WEB}\n", f"- {WEB}\n- src/web/src/App.opening.test.js\n", 1
    )
    assert problems_with("story", draft) == ""


def test_a_story_shaped_like_a_right_sized_one_passes() -> None:
    """Five examples, four screen states, speed, new saved data and two areas with a reason."""
    extra = (
        "\n- E{n}. Given Sam is signed out, when Sam opens Sign-ins, then Sam signs in."
    )
    draft = STORY.replace(E2, E2 + "".join(extra.format(n=n) for n in (3, 4, 5)))
    draft = with_card(
        draft,
        **{
            "Functional criteria": "5",
            "Extra screen states": "4 (empty, error, saving, saved)",
            "Data movements": "entered 1, shown 1, saved 1",
        },
    )
    draft = draft.replace("N2 (access)", "N2 (speed)")
    draft = draft.replace(
        "- Calibration:",
        "- Why guarded areas belong together: one journey step\n- Calibration:",
    )
    assert problems_with("story", with_second_area(draft)) == ""


def test_a_story_shaped_like_a_33_criteria_one_must_split() -> None:
    extra = (
        "\n- E{n}. Given Sam is signed out, when Sam opens Sign-ins, then Sam signs in."
    )
    draft = STORY.replace(E2, E2 + "".join(extra.format(n=n) for n in range(3, 34)))
    draft = with_card(draft, **{"Functional criteria": "33"})
    found = problems_with("story", with_second_area(draft))
    assert "Split this story" in found and "33 functional criteria" in found


def test_the_default_kinds_do_not_count_but_others_do(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    speed = STORY.replace("N2 (access)", "N2 (speed)")
    assert problems_with("story", speed) == ""
    monkeypatch.setitem(issues.SIZE_LIMITS, "kinds", 0)
    assert "kinds of non-functional criteria" in problems_with("story", speed)


def test_data_movements_may_be_written_loosely() -> None:
    for line in ("saved 1", "saved: 1, shown 2", "2 shown, 1 saved"):
        assert (
            problems_with("story", with_card(STORY, **{"Data movements": line})) == ""
        )


def test_a_story_names_its_journey_step() -> None:
    assert "Journey step must start" in problems_with(
        "story", replaced(STORY, "Journey step", "the first one")
    )
    none = replaced(STORY, "Journey step", "None: it only sets things up")
    assert "Journey step must start" in problems_with("story", none)
    prepares = replaced(
        none, "Outcome", "This only prepares for story 2: it adds a route."
    )
    assert "Journey step" not in problems_with("story", prepares)


@pytest.mark.parametrize(
    "step", ["J1, steps 1-3", "J1, step 2; J2, step 1", "J1, steps 1, 3", "J2, step 4"]
)
def test_a_journey_step_may_be_a_range_or_a_list(step: str) -> None:
    assert "Journey step" not in problems_with(
        "story", replaced(STORY, "Journey step", step)
    )


def test_a_malformed_journey_step_list_is_refused() -> None:
    bad = replaced(STORY, "Journey step", "J1, steps 1-3, J2, step 1")
    assert "Journey step must start" in problems_with("story", bad)


def test_size_card_values_must_have_the_documented_shape() -> None:
    for name, value, text in (
        ("Data movements", "lots", "Data movements must say how much is saved"),
        ("Open questions", "one blocking", "Open questions must start like"),
    ):
        assert text in problems_with("story", with_card(STORY, **{name: value}))


def test_a_non_functional_criterion_needs_a_kind() -> None:
    draft = STORY.replace("N1 (privacy)", "N1")
    assert "Write N1 like" in problems_with("story", draft)
    none = replaced(
        STORY, "Non-functional criteria", "None: nothing is saved or secret"
    )
    assert problems_with("story", none) == ""


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("- E1. Given", "- E1 Given", "Write example 1"),
        ("- E1. Given", "- F1. Given", "Write example 1"),
        ("- E2. Given", "- E3. Given", "Write example 2"),
        ("- E1. Given", "- Given", "Write example 1"),
        ("Given Sam is signed in", "Sam is signed in", "E1 needs Given, when"),
        ("then both are listed", "both are listed", "E1 needs Given, when"),
        ("when Sam opens Sign-ins, then both", "then both", "E1 needs Given, when"),
        ("then this device", "THEN this device", ""),
        ("Given Sam is using", "GIVEN Sam is using", ""),
        ("### Examples\n\n", "### Examples\n\nSome words.\n\n", "Write each example"),
    ],
)
def test_story_examples_are_given_when_then(old: str, new: str, problem: str) -> None:
    assert old in STORY
    found = problems_with("story", STORY.replace(old, new))
    assert (problem in found) if problem else found == ""


def test_a_story_cant_use_the_old_criteria() -> None:
    draft = STORY.replace("### Examples", "### Acceptance criteria")
    assert "Use exactly these ### headings" in problems_with("story", draft)
    draft = STORY.replace("- E1. ", "- F1. ")
    assert "Write example 1" in problems_with("story", draft)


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
    """File all four, in order. The owner approves only the feature."""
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
        if kind == "feature":
            assert github.labels(number) == {"factory:needs-owner"}
            filed["labels"].append({"name": FEATURE_YES})
            github.events[number] = [github.event("labeled", EARLIER, FEATURE_YES)]
    assert github.labels(11) == github.labels(13) == set()
    assert github.labels(14) == {"factory:guarded"}
    design = github.shown(github.issues[13])
    assert (feature_of(design), folders_of(design)) == (12, [AUTH])


def test_a_design_needs_no_approval_of_its_own(github: Fake) -> None:
    assert github.labels(13) == set()
    session(github).file_draft("story", STORY)
    assert github.sub_issues[13] == [github.issues[14]]


def test_a_design_with_no_feature_is_refused() -> None:
    draft = DESIGN.replace("#12", "None: this changes no behavior.")
    assert "Feature must be a number" in problems_with("design", draft)
    github = Fake()
    with pytest.raises(issues.Stop, match="Feature must be a number"):
        session(github).file_draft("design", draft)
    assert github.changes == []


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
    ("old", "new", "problem"),
    [
        ("# [Story] See", "# [Story] Look", "calls this story `See"),
        ("you can see where", "you can find where", "outcome for this is"),
        (f"- {WEB}", f"- {WEB}\n- docs", "doesn't give `docs`"),
        ("### Waits for\n\nNothing", "### Waits for\n\n#99", "can only name other"),
        ("story 1", "story 3", "has no story 3"),
    ],
)
def test_a_story_that_differs_from_its_design_is_refused(
    github: Fake, old: str, new: str, problem: str
) -> None:
    assert old in STORY
    with pytest.raises(issues.Stop, match=re.escape(problem)):
        session(github).file_draft("story", STORY.replace(old, new))
    assert github.changes == []


def test_a_story_waits_for_what_the_design_says(github: Fake) -> None:
    github.add_story(14)
    with pytest.raises(issues.Stop, match="says this waits for story 1"):
        session(github).file_draft("story", SECOND.replace("#14", "Nothing"))
    github.issues[14] |= {"state": "closed", "state_reason": "not_planned"}
    with pytest.raises(issues.Stop, match="open or finished"):
        session(github).file_draft("story", SECOND)
    assert github.changes == []


def test_a_story_cant_be_filed_twice(github: Fake) -> None:
    github.add_story(14)
    with pytest.raises(issues.Stop, match="Story 1 is already filed as #14"):
        session(github).file_draft("story", STORY.replace("] See", "] Again"))
    assert github.changes == []


def test_a_story_that_was_dropped_can_be_filed_again(github: Fake) -> None:
    github.add_story(14, state="closed", state_reason="not_planned")
    session(github).file_draft("story", STORY)


def test_stories_can_be_filed_ahead_of_the_ones_unfinished(github: Fake) -> None:
    github.add_story(14)
    github.add_story(15, title="[Story] Something else")
    github.issues[15]["body"] = github.issues[15]["body"].replace("story 1", "story 3")
    session(github).file_draft("story", SECOND)


THREE_STORIES = DESIGN.replace(
    "### Technical design\n",
    """#### 3. See when each one ends

After this merges, you can see when each sign-in ends.

- **Folders:** src/web/src/features/sign_ins
- **Waits for:** story 1
- **Technical design:** Each row shows the end time.

### Technical design
""",
    1,
)


def lapse(github: Fake, number: int, how: str) -> None:
    if how == "unlabelled":
        github.issues[number]["labels"] = []
    elif how == "edited":
        github.edited[number] = LATER
    elif how == "renamed":
        github.events[number].append(github.event("renamed", LATER))
    elif how == "someone else":
        github.issues[number]["user"] = user("someone")
    elif how == "unlinked":
        github.sub_issues[12] = []
    else:
        github.issues[number]["state"] = "closed"


FEATURE_LAPSES = ["unlabelled", "edited", "renamed", "someone else", "closed"]


@pytest.mark.parametrize("how", FEATURE_LAPSES)
def test_a_design_needs_its_features_approval_to_stand(github: Fake, how: str) -> None:
    github.issues[13]["state"] = "closed"
    lapse(github, 12, how)
    with pytest.raises(issues.Stop, match="#12"):
        session(github).file_draft("design", THREE_STORIES.replace("] S", "] Then s"))
    assert github.changes == []


@pytest.mark.parametrize(
    ("number", "how"),
    [(12, how) for how in FEATURE_LAPSES]
    + [(13, "someone else"), (13, "closed"), (13, "unlinked")],
)
def test_a_story_needs_its_feature_and_design_to_stand(
    github: Fake, number: int, how: str
) -> None:
    lapse(github, number, how)
    with pytest.raises(issues.Stop, match=f"#{number}|#13"):
        session(github).file_draft("story", STORY)
    assert github.changes == []


def test_a_design_that_isnt_the_owners_or_isnt_linked_is_refused(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.issues[13]["user"] = user("stranger")
    with pytest.raises(issues.Stop, match="Design #13 wasn't filed from @lucusc"):
        session(github).file_draft("story", STORY)
    github.issues[13]["user"] = user(OWNER)
    github.sub_issues[12] = []
    with pytest.raises(issues.Stop, match="isn't a sub-issue of it"):
        session(github).file_draft("story", STORY)
    assert github.changes == []


def test_a_larger_design_is_filed_once_its_feature_is_approved(github: Fake) -> None:
    github.issues[13]["state"] = "closed"
    draft = stories_of(6).replace("] Sign", "] Then sign")
    session(github).file_draft("design", draft)
    assert github.issues[14] in github.sub_issues[12]
    assert github.labels(14) == set()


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


def test_ask_is_only_for_stories() -> None:
    with pytest.raises(SystemExit):
        issues.read_arguments(["file", "design", "draft.md", "--ask"])


# Labels


def test_ready_is_added_when_nothing_is_in_the_way(open_github: Fake) -> None:
    add_open_story(open_github, 15)
    open_github.blocked_by[15] = [
        add_open_story(open_github, 14, state="closed", state_reason="completed")
    ]
    session(open_github).sync()
    assert open_github.labels(15) == {"factory:ready"}
    assert open_github.labels(14) == set()
    assert open_github.labels(13) == set()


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
        # The design now has an order that the filed story doesn't follow.
        ("order", "The design says this waits for story 1"),
        # The design now words the outcome differently.
        ("outcome", "The design's outcome for this is"),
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
    if change == "order":
        second["body"] = second["body"].replace("#14", "Nothing")
        open_github.blocked_by[15] = []
    else:
        design = open_github.issues[13]
        design["body"] = design["body"].replace("you can sign one", "you can end one")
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


@pytest.mark.parametrize("renamed", [False, True])
def test_previews_show_whether_an_approved_feature_was_changed(
    github: Fake, capsys: pytest.CaptureFixture[str], renamed: bool
) -> None:
    draft = FEATURE.replace("sign-ins", "sign-ins, listed together,", 1)
    if renamed:
        draft = draft.replace("] Sign out", "] Forget", 1)
    title, body = issues.read_draft("feature", draft)
    assert body != github.issues[12]["body"]
    assert (title != github.issues[12]["title"]) == renamed

    preview = session(github, apply=False)
    if renamed:
        preview.file_draft("feature", draft)
        assert f"Preview: file {title!r}\n" in capsys.readouterr().out
    else:
        with pytest.raises(issues.Stop, match="#12 has this title but different text"):
            preview.file_draft("feature", draft)

    github.issues[12] |= {"title": title, "body": body}
    preview.file_draft("feature", draft)
    shown = capsys.readouterr().out
    assert shown == "Preview: #12: add factory:needs-owner\n"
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


def test_ready_waits_until_the_factory_guide_allows_it(open_github: Fake) -> None:
    add_open_story(open_github, 14)
    session(open_github, guide="No exception yet.").sync()
    assert open_github.changes == []


@pytest.mark.parametrize(
    ("number", "change"),
    [(12, change) for change in ("unlabelled", "edited", "renamed", "closed")]
    + [(12, "reopened"), (13, "closed"), (13, "someone else"), (13, "unlinked")],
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
    if change == "reopened":
        github.events[number].append(github.event(change, LATER))
    else:
        lapse(github, number, change)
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


def test_sync_shows_which_features_wait_for_the_owner(
    open_github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    session(open_github).sync()
    assert "#12: approval stands\n" in capsys.readouterr().out
    open_github.edited[12] = LATER
    session(open_github).sync()
    assert open_github.labels(12) == {FEATURE_YES, "factory:needs-owner"}
    assert open_github.labels(13) == set()
    shown = capsys.readouterr().out
    assert "#12: approval doesn't stand. Feature #12 was edited after" in shown
    assert "#13" not in shown


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("link", "Design #13 names feature #12, but isn't a sub-issue of it."),
        ("feature", "Feature #12 was edited after it was approved."),
        ("stranger", "Design #13 wasn't filed from @lucusc's account."),
    ],
)
def test_sync_says_why_a_story_isnt_covered(
    open_github: Fake, capsys: pytest.CaptureFixture[str], change: str, reason: str
) -> None:
    add_open_story(open_github, 14, "factory:ready")
    if change == "link":
        open_github.sub_issues[12] = []
    elif change == "feature":
        open_github.edited[12] = LATER
    else:
        open_github.issues[13]["user"] = user("stranger")
    session(open_github, apply=False).sync()
    out = capsys.readouterr().out
    reason = reason if change != "stranger" else "It isn't linked to a design"
    assert f"#14: not ready. {reason}" in out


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


def test_other_designs_dont_get_in_the_way(open_github: Fake) -> None:
    github = open_github
    title, renamed = "See where you're signed in", "See which devices are signed in"
    github.add_draft(21, "feature", FEATURE.replace("] ", "] Then ", 1), FEATURE_YES)
    github.events[21][0]["created_at"] = EARLIER
    other = opened(DESIGN).replace("] ", "] Then ", 1).replace("#12", "#21")
    github.add_draft(22, "design", other.replace(title, renamed))
    github.sub_issues[11].append(github.issues[21])
    github.sub_issues[21] = [github.issues[22]]

    story = opened(STORY)
    session(github).file_draft("story", story)
    story = story.replace(title, renamed).replace("#13,", "#22,")
    session(github).file_draft("story", story)
    assert github.sub_issues[13] == [github.issues[23]]
    assert github.sub_issues[22] == [github.issues[24]]

    session(github).sync()
    assert github.labels(23) == github.labels(24) == {"factory:ready"}
    assert github.labels(12) == github.labels(21) == {FEATURE_YES}
    assert github.labels(13) == github.labels(22) == set()

    github.edited[21] = LATER
    session(github).sync()
    assert "factory:ready" not in github.labels(24)
    assert github.labels(23) == {"factory:ready"}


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
    assert (
        waiting(github, capsys)
        == "Start: #12, plan it in one comment on the feature, then file its stories.\n"
    )

    # One that names the feature counts, even before it's linked.
    github.issues[13] = design
    says = "Look: #13. Design #13 names feature #12, but isn't a sub-issue of it."
    assert waiting(github, capsys).startswith(says)
    design["user"] = user("stranger")
    assert (
        waiting(github, capsys)
        == "Start: #12, plan it in one comment on the feature, then file its stories.\n"
    )

    design["user"] = user(OWNER)
    github.add_draft(20, "design", DESIGN.replace("] ", "] Then ", 1))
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


def test_a_design_needs_no_label_to_have_its_stories_filed(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    assert github.labels(13) == set()
    says = "Start: #13, file story 1 and story 2, then start story 1.\n"
    assert waiting(github, capsys) == says


def test_a_design_with_many_stories_files_them_all_up_front(
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = approved(stories_of(6))
    says = (
        "Start: #13, file story 1 and story 2 and story 3 and story 4 and story 5 "
        "and story 6, then start story 1.\n"
    )
    assert waiting(github, capsys) == says


def test_a_design_that_isnt_the_owners_or_isnt_linked_isnt_started(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.sub_issues[12] = []
    assert waiting(github, capsys).startswith("Look: #13. Design #13 names feature")
    github.sub_issues[12] = [github.issues[13]]
    github.issues[13]["user"] = user("stranger")
    assert "#13" not in waiting(github, capsys)


def test_a_design_needs_its_stories_filed_as_the_earlier_ones_finish(
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = approved(THREE_STORIES)
    says = "Start: #13, file story 1 and story 2 and story 3, then start story 1.\n"
    assert waiting(github, capsys) == says
    first = github.add_story(14)
    says = "Start: #13, file story 2 and story 3, then start #14, its first story.\n"
    assert waiting(github, capsys) == says
    second = github.add_story(15, draft=SECOND)
    says = "Start: #13, file story 3, then start #14, its first story.\n"
    assert waiting(github, capsys) == says
    github.add_pull(17, [], body="Closes #14")
    assert waiting(github, capsys) == "Start: #13, file story 3.\n"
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
        first["body"] = first["body"].replace("you can see where", "you can find where")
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


@pytest.mark.parametrize("change", ["edited", "renamed", "someone else", "stranger"])
def test_a_features_approval_that_doesnt_stand_is_named(
    github: Fake, capsys: pytest.CaptureFixture[str], change: str
) -> None:
    github.issues.pop(13)
    github.sub_issues[12] = []
    if change == "edited":
        github.edited[12] = LATER
    elif change == "renamed":
        github.events[12].append(github.event("renamed", LATER))
    elif change == "someone else":
        github.events[12] = [github.event("labeled", LATER, FEATURE_YES, "someone")]
    else:
        github.issues[12]["user"] = user("stranger")
    shown = waiting(github, capsys)
    assert "Look: #12. " in shown and "Start: #12" not in shown

    # Without the label, it's only waiting for the owner.
    github.issues[12]["labels"] = []
    assert "#12" not in waiting(github, capsys)


def test_waiting_names_a_lapsed_feature_approval_for_a_design(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.edited[12] = LATER
    shown = waiting(github, capsys)
    assert "Look: #13. Feature #12 was edited after it was approved." in shown
    assert "Start" not in shown


def test_one_problem_doesnt_hide_other_work(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.edited[12] = LATER
    github.add_draft(21, "feature", FEATURE.replace("] ", "] Then ", 1), FEATURE_YES)
    lines = waiting(github, capsys).splitlines()
    assert (
        lines[0]
        == "Start: #21, plan it in one comment on the feature, then file its stories."
    )
    assert lines[1].startswith("Look: #12. Feature #12 was edited after")


def test_nothing_starts_while_paused(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.add_issue(5, "factory:paused", state="closed")
    assert waiting(github, capsys) == "The factory is paused, so start nothing.\n"
    assert all(method == "GET" for method, _ in github.sent)


def test_nothing_starts_under_a_stopped_feature(
    github: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    github.issues[12]["labels"].append({"name": "factory:stop"})
    github.events[12].append(github.event("labeled", LATER, "factory:stop"))
    out = waiting(github, capsys)
    assert out.startswith("Stopped: #12")
    assert "Start: #12" not in out


@pytest.mark.parametrize(
    "failing",
    ["labels=factory:paused", "/issues?state=all&per", "/graphql", "/12/sub_issues"]
    + ["/12/events", "/13/sub_issues", "/pulls"],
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


def test_stopped_says_when_an_item_or_the_line_is_stopped(
    github: Fake,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(issues.GitHub, "from_environment", lambda: github)
    assert issues.main(["stopped", "12"]) == 0
    assert "#12 is not stopped." in capsys.readouterr().out

    github.issues[12]["labels"].append({"name": "factory:stop"})
    github.events[12].append(github.event("labeled", LATER, "factory:stop"))
    assert issues.main(["stopped", "12"]) == 1
    assert "Stopped: #12" in capsys.readouterr().err


def test_a_story_may_wait_for_a_story_of_another_design() -> None:
    body = STORY.replace("### Waits for\n\nNothing", "### Waits for\n\n#99")
    design = DESIGN
    assert "can only name other" in "\n".join(issues.order_problems(body, design, []))
    assert not any(
        "can only name other" in p
        for p in issues.order_problems(body, design, [], frozenset({99}))
    )


# A feature with no design


def under_feature(github: Fake) -> Fake:
    """Make story 1 a story of feature #12 and take the design away."""
    github.issues.pop(13)
    github.sub_issues = {11: [github.issues[12]], 12: []}
    return github


def feature_story(draft: str = STORY) -> str:
    return draft.replace("#13, story", "#12, story")


def test_a_story_can_be_filed_straight_under_its_approved_feature() -> None:
    github = under_feature(approved(DESIGN))
    session(github).file_draft("story", feature_story())
    assert github.sub_issues[12] == [github.issues[13]]
    assert github.labels(13) == {"factory:guarded"}


def test_stories_under_a_feature_wait_for_each_other_and_are_not_repeated() -> None:
    github = under_feature(approved(DESIGN))
    session(github).file_draft("story", feature_story())
    second = feature_story(SECOND).replace("#14", "#13")
    session(github).file_draft("story", second)
    assert [item["number"] for item in github.blocked_by[14]] == [13]
    with pytest.raises(issues.Stop, match="Story 1 is already filed as #13"):
        session(github).file_draft("story", feature_story().replace("] See", "] Again"))
    with pytest.raises(issues.Stop, match="can only name other stories"):
        session(github).file_draft("story", second.replace("#13", "#99"))


def test_a_story_under_a_feature_needs_the_approval_to_stand() -> None:
    github = under_feature(approved(DESIGN))
    github.edited[12] = LATER
    with pytest.raises(issues.Stop, match="edited after it was approved"):
        session(github).file_draft("story", feature_story())
    assert github.changes == []


def test_the_picker_knows_a_feature_already_has_its_plan(
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = under_feature(approved(opened(DESIGN)))
    assert "plan it in one comment" in waiting(github, capsys)
    github.add_comment(12, "Looks fine", user=user("someone"))
    assert "plan it in one comment" in waiting(github, capsys)
    github.add_comment(12, "## Plan\n\nApproach.")
    assert "file its stories from the plan comment" in waiting(github, capsys)


def test_the_picker_starts_the_first_story_of_a_feature_with_no_design(
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = under_feature(approved(opened(DESIGN)))
    github.add_story(13, draft=feature_story(opened(STORY)))
    github.sub_issues[12] = [github.issues[13]]
    github.sub_issues[13] = []
    assert waiting(github, capsys) == "Start: #12, start #13, its first story.\n"
    close(github.issues[13])
    assert "Every story is finished" in waiting(github, capsys)
