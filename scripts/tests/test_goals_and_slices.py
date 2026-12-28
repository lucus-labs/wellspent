import importlib.util
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from factory.policy import Policy
from factory.tests.fakes import OWNER, REPO, FakeGitHub, user

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / ".github/skills/goals-and-slices"
spec = importlib.util.spec_from_file_location("goals", SKILL / "goals.py")
assert spec and spec.loader
goals = importlib.util.module_from_spec(spec)
sys.modules["goals"] = goals
spec.loader.exec_module(goals)

POLICY = Policy.load()
APPROVED = "factory:plan-approved"
AUTH, WEB = "src/api/app/modules/auth", "src/web/src/features/sign_ins"
EARLIER, LATER = "2026-12-27T01:00:00Z", "2026-12-27T09:00:00Z"
YES_AT = "2026-12-27T06:00:00Z"
GOAL_BODY = f"""### Outcome
You can sign out a device you no longer use.
### Done when
- The device has to sign in again.
### Folders
{AUTH}
### Not included
Naming devices.
### Ask me about
Nothing."""
GOAL = f"""# Sign out a device
{GOAL_BODY}
## Slices
1. After this merges, you can see where you're signed in.
   - {AUTH}
   - {WEB}
2. After this merges, you can sign one of them out.
   - {AUTH}
"""
OPEN_GOAL = GOAL.replace(f"   - {AUTH}\n   -", "   -").replace(AUTH, WEB)
OPEN_BODY = goals.read_draft(OPEN_GOAL)[1]
SLICE = f"""# See where you're signed in
### User need
After this merges, you can see where you're signed in.
### Acceptance criteria
- The page lists each sign-in.
### Folders
{WEB}
### UX review
Navigation, New required fields
### Context
Part of #10."""


class Fake(FakeGitHub):
    """GitHub with the parts this script uses, which keeps what it's sent."""

    def __init__(self) -> None:
        super().__init__()
        self.sub_issues: dict[int, list[Any]] = {}
        self.blocked_by: dict[int, list[Any]] = {}
        self.known = {*goals.LABELS, APPROVED}
        self.changes: list[str] = []

    def add_issue(self, number: int, *labels: str, **changes: Any) -> dict[str, Any]:
        extra = {"id": number + 1000, "state_reason": None}
        return super().add_issue(number, *labels, **extra | changes)

    def request(self, method: str, path: str, body: Any = None) -> Any:
        short = path.removeprefix(f"/repos/{REPO}")
        if method == "GET" and short.startswith("/labels"):
            return [{"name": name} for name in self.known]
        if method == "GET" and "/dependencies/blocked_by" in short:
            return self.blocked_by.get(int(short.split("/")[2]), [])
        if method == "GET" or path == "/graphql":
            return super().request(method, path, body)

        self.changes.append(f"{method} {short}")
        if short == "/issues":
            return self.add_issue(max(self.issues, default=0) + 1, **body)
        number, action = int(short.split("/")[2]), short.split("/", 3)[3]
        issue, by_id = self.issues[number], {i["id"]: i for i in self.issues.values()}
        if action == "lock":
            issue["locked"] = True
        elif action == "labels":
            issue["labels"] += [{"name": name} for name in body["labels"]]
        elif action.startswith("labels/"):
            gone = action.removeprefix("labels/")
            issue["labels"] = [i for i in issue["labels"] if i["name"] != gone]
        elif action == "comments":
            self.add_comment(number, body["body"])
        elif action == "sub_issues":
            self.sub_issues.setdefault(number, []).append(by_id[body["sub_issue_id"]])
        else:
            self.blocked_by.setdefault(number, []).append(by_id[body["issue_id"]])
        return None

    def labels(self, number: int) -> set[str]:
        return {label["name"] for label in self.issues[number]["labels"]}

    def add_slice(self, number: int, *labels: str, **changes: Any) -> dict[str, Any]:
        body = goals.read_draft(SLICE)[1]
        defaults = {"title": f"Slice {number}", "body": body, "locked": True}
        issue = self.add_issue(number, *labels, **defaults | changes)
        self.sub_issues.setdefault(10, []).append(issue)
        return issue


def session(
    github: Fake, *, apply: bool = True, guide: str = "goals-and-slices"
) -> Any:
    return goals.Goals(github, POLICY, guide, apply=apply)


@pytest.fixture(params=["guarded", "open"])
def github(request: pytest.FixtureRequest) -> Fake:
    """GitHub with one approved goal, #10, of each kind."""
    fake = Fake()
    if request.param == "guarded":
        fake.add_issue(10, "factory:goal", APPROVED, body=GOAL_BODY)
    else:
        fake.add_issue(10, "factory:goal", body=OPEN_BODY)
        fake.add_comment(10, f"{goals.YES}\n\n> yes")
    return fake


def test_good_drafts_pass(tmp_path: Path) -> None:
    for kind, text in (("goal", GOAL), ("goal", OPEN_GOAL), ("slice", SLICE)):
        draft = tmp_path / "draft.md"
        draft.write_text(text, encoding="utf-8")
        assert goals.main(["check", kind, str(draft)]) == 0


def test_the_worked_example_passes() -> None:
    drafts = re.findall(
        r"^```markdown\n(.*?)^```",
        (SKILL / "SKILL.md").read_text(),
        re.MULTILINE | re.DOTALL,
    )
    goal, item = drafts
    assert goals.goal_problems(POLICY, *goals.read_draft(goal)) == []
    assert goals.slice_problems(POLICY, *goals.read_draft(item)[:2]) == []


def test_slices_match_the_issue_form() -> None:
    form = (ROOT / ".github/ISSUE_TEMPLATE/feature_or_task.yml").read_text()
    assert ", ".join(re.findall(r"label: (.+)", form)) == goals.SLICE_HEADINGS
    assert ", ".join(
        re.findall(r"^        - (.+)", form.split("options:")[1], re.MULTILINE)
    ) == (goals.UX_OPTIONS)


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("# Sign out a device", "", "Start with a title"),
        ("### Not included", "### Later", "Use exactly these ### headings"),
        ("Naming devices.", "", "Not included is empty"),
        ("Naming devices.", "<!-- hi --> x", "hidden comments"),
        ("no longer use.", "no longer use. You can name it.", "one sentence"),
        ("Naming devices.", "word " * 200, "Keep it under 200"),
        (f"\n{AUTH}\n", f"\n{AUTH}\n{WEB}\n", "mixes guarded and open"),
        (f"\n{AUTH}\n", f"\n{AUTH}\nscripts\n", "No slice uses `scripts`"),
        (f"\n{AUTH}\n", "\nscripts\n", f"needs `{AUTH}`"),
        (f"   - {WEB}", "   - factory/gate.py", "Tier 3"),
        (f"   - {WEB}", "   - ../secrets", "isn't a plain path"),
        ("2. After", "3. After", "Number the items"),
        ("2. After", "After", "two to four slices. This has 1"),
        ("After this merges, you can see", "Add a table to see", "must start with"),
        (
            "After this merges, you can sign",
            "This only prepares for slice 1: sign",
            "later",
        ),
        (f"   - {AUTH}\n   - {WEB}\n", "", "Slice 1 lists no paths"),
    ],
)
def test_broken_goal_rules_are_named(old: str, new: str, problem: str) -> None:
    assert old in GOAL
    problems = goals.goal_problems(POLICY, *goals.read_draft(GOAL.replace(old, new)))
    assert problem in "\n".join(problems)


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("### Context", "### Notes", "Use exactly these ### headings"),
        ("After this merges, you can", "Someone can", "User need must say"),
        (WEB, "factory", "Tier 3"),
        ("Navigation,", "None of these,", "UX review must be"),
        ("Navigation,", "Colours,", "UX review must be"),
    ],
)
def test_broken_slice_rules_are_named(old: str, new: str, problem: str) -> None:
    title, body, _ = goals.read_draft(SLICE.replace(old, new))
    assert problem in "\n".join(goals.slice_problems(POLICY, title, body))


def test_nothing_is_sent_without_apply(github: Fake) -> None:
    github.add_slice(11)
    github.add_slice(12, "factory:ready", "factory:needs-owner")
    preview = session(github, apply=False)
    preview.sync()
    preview.file_goal(GOAL)
    preview.file_goal(OPEN_GOAL.replace("# Sign", "# Then sign"), yes="yes")
    github.issues[12]["state"] = "closed"
    preview.file_slice(SLICE, 10, [11])
    assert github.changes == []


def test_filing_goals() -> None:
    github = Fake()
    session(github).file_goal(GOAL)
    assert github.labels(1) == {"factory:goal", "factory:needs-owner"}
    assert github.issues[1]["locked"] and 1 not in github.comments
    with pytest.raises(goals.Stop, match="--yes"):
        session(github).file_goal(OPEN_GOAL)
    session(github).file_goal(OPEN_GOAL.replace("# Sign", "# Then sign"), yes="Yes, go")
    assert github.labels(2) == {"factory:goal"}
    assert github.comments[2][0]["body"].endswith("> Yes, go")
    assert session(github).approval_problem(github.issues[2]) is None


def test_filing_a_slice_links_and_labels_it(github: Fake) -> None:
    github.add_slice(11)
    session(github).file_slice(SLICE, 10, [11], ask=True)
    assert github.issues[12]["locked"]
    assert github.labels(12) == {"factory:needs-owner"}
    assert [item["number"] for item in github.sub_issues[10]] == [11, 12]
    assert [item["number"] for item in github.blocked_by[12]] == [11]
    sent = len(github.changes)
    session(github).file_slice(SLICE, 10, [11], ask=True)
    assert len(github.changes) == sent, "Running it again must not file it twice."


def test_an_unfinished_filing_can_be_finished(github: Fake) -> None:
    github.failing = "/sub_issues"
    github.sub_issues[10] = []
    title, body, _ = goals.read_draft(SLICE)
    new = goals.Filing(title, body, set(), goal=10)
    with pytest.raises(goals.Stop, match="#11 isn't finished"):
        session(github).file(new)
    github.failing = None
    session(github).file(new)
    assert [item["number"] for item in github.sub_issues[10]] == [11]


def test_a_guarded_slice_needs_a_goal_that_lists_its_folders(github: Fake) -> None:
    draft = SLICE.replace(WEB, AUTH)
    if AUTH in github.issues[10]["body"]:
        session(github).file_slice(draft, 10, None)
        assert github.labels(11) == {"factory:guarded"}
    else:
        with pytest.raises(goals.Stop, match="doesn't cover"):
            session(github).file_slice(draft, 10, None)


@pytest.mark.parametrize(
    ("draft", "after", "problem"),
    [
        (SLICE, None, "Say what this waits for"),
        (SLICE, [99], "can only name other slices of goal #10"),
        (SLICE.replace("#10", "#100"), [0], "Context must name the goal, #10"),
    ],
)
def test_a_slice_must_fit_its_goal(
    github: Fake, draft: str, after: list[int] | None, problem: str
) -> None:
    github.add_slice(11)
    with pytest.raises(goals.Stop, match=problem):
        session(github).file_slice(draft, 10, after)
    assert github.changes == []


def test_a_slice_needs_an_approved_goal(github: Fake) -> None:
    github.edited[10] = LATER
    with pytest.raises(goals.Stop):
        session(github).file_slice(SLICE, 10, None)
    assert github.changes == []


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"pull_request": {}}, "#11 has this title but is a pull request"),
        ({"user": user("someone")}, "#11 has this title but the owner didn't write it"),
        ({"body": "Something else"}, "#11 has this title but different text"),
    ],
)
def test_only_the_owners_own_matching_issue_is_resumed(
    github: Fake, changes: dict[str, Any], problem: str
) -> None:
    title, body, _ = goals.read_draft(SLICE)
    github.add_issue(11, **{"title": title, "body": body} | changes)
    with pytest.raises(goals.Stop, match=problem):
        session(github).file_slice(SLICE, 10, None)
    assert github.changes == []


def test_read_back_checks_who_wrote_the_issue(github: Fake) -> None:
    title, body, _ = goals.read_draft(SLICE)
    github.add_slice(11, title=title, body=body, user=user("someone"))
    with pytest.raises(goals.Stop, match="match: author"):
        session(github).read_back(11, goals.Filing(title, body, set(), goal=10))


def test_filing_stops_when_github_saved_something_else(github: Fake) -> None:
    title, body, _ = goals.read_draft(SLICE)
    github.add_issue(11, title=title, body=body)
    new = goals.Filing(title, body, {"factory:guarded"}, goal=10)
    with pytest.raises(goals.Stop, match="match: lock, labels, link to its goal"):
        session(github).read_back(11, new)


def test_a_third_unfinished_slice_is_refused(github: Fake) -> None:
    github.add_slice(11)
    github.add_slice(12)
    with pytest.raises(goals.Stop, match="two unfinished slices"):
        session(github).file_slice(SLICE, 10, [0])
    github.issues[12] |= {"state": "closed", "state_reason": "completed"}
    session(github).file_slice(SLICE, 10, [0])


def test_nothing_is_filed_or_labelled_while_paused(github: Fake) -> None:
    github.add_issue(5, "factory:paused", state="closed")
    github.add_slice(11)
    github.add_slice(12, "factory:ready", body="### Folders\nscripts")
    with pytest.raises(goals.Stop, match="paused"):
        session(github).file_goal(GOAL)
    session(github).sync()
    assert github.changes == ["DELETE /issues/12/labels/factory:ready"]


def test_only_known_labels_that_exist_can_be_added(github: Fake) -> None:
    for label in (APPROVED, "factory:paused"):
        with pytest.raises(goals.Stop, match="can't add"):
            session(github).set_label(github.add_issue(20), label, True)
    github.known.remove("factory:needs-owner")
    with pytest.raises(goals.Stop, match="create factory:needs-owner"):
        session(github).file_goal(GOAL)
    assert github.changes == []


def test_ready_is_added_when_nothing_is_in_the_way(github: Fake) -> None:
    github.add_slice(11)
    github.blocked_by[11] = [
        github.add_slice(12, state="closed", state_reason="completed")
    ]
    session(github).sync()
    assert "factory:ready" in github.labels(11)


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"locked": False}, "locked issue the owner filed"),
        ({"user": user("someone")}, "locked issue the owner filed"),
        ({"body": f"### Folders\n{AUTH}"}, "only in open folders"),
        ({"body": "No folders."}, "only in open folders"),
        ({"labels": [{"name": "factory:needs-owner"}]}, "question for the owner"),
    ],
)
def test_ready_comes_off_when_a_slice_stops_qualifying(
    github: Fake,
    capsys: pytest.CaptureFixture[str],
    changes: dict[str, Any],
    problem: str,
) -> None:
    item = github.add_slice(11)
    item |= changes
    item["labels"] = [*item["labels"], {"name": "factory:ready"}]
    session(github).sync()
    assert "factory:ready" not in github.labels(11)
    assert problem in capsys.readouterr().out


@pytest.mark.parametrize(
    ("state", "reason"), [("open", None), ("closed", "not_planned")]
)
def test_ready_waits_until_the_earlier_slice_is_finished(
    github: Fake, state: str, reason: str | None
) -> None:
    github.add_slice(11)
    github.blocked_by[11] = [github.add_slice(12, state=state, state_reason=reason)]
    session(github).sync()
    assert "factory:ready" not in github.labels(11)


def test_ready_waits_until_the_factory_guide_allows_it(github: Fake) -> None:
    github.add_slice(11)
    session(github, guide="No exception yet.").sync()
    assert github.changes == []


@pytest.mark.parametrize("change", ["edited", "renamed", "closed", "reopened"])
@pytest.mark.parametrize("remove_only", [False, True])
def test_ready_comes_off_when_approval_lapses(
    github: Fake, change: str, remove_only: bool
) -> None:
    github.add_slice(11, "factory:ready")
    github.add_slice(12, "factory:ready", assignees=[user(OWNER)])
    github.add_slice(13, "factory:ready")
    github.add_pull(14, [], body=f"Fixes {REPO}#13")
    session(github).sync()
    assert github.changes == []
    if change == "edited":
        github.edited[10] = LATER
    else:
        github.events[10].append(github.event(change, LATER))
    if change == "closed":
        github.issues[10]["state"] = "closed"
    session(github).sync(remove_only=remove_only)
    assert "factory:ready" not in github.labels(11)
    assert "factory:ready" in github.labels(12) & github.labels(13)


def test_a_recorded_yes_must_stand() -> None:
    github = Fake()
    goal = github.add_issue(10, "factory:goal", body=OPEN_BODY)
    problem = session(github).approval_problem
    assert problem(goal)
    github.add_comment(10, f"{goals.YES}\n\n> yes")
    github.edited[10] = EARLIER
    assert problem(goal) is None
    github.edited[10] = YES_AT
    assert problem(goal), "An edit in the same second counts as later."
    github.edited = {"comment-10": YES_AT}
    assert problem(goal), "An edited yes doesn't count."
    github.edited, github.comments[10][0]["user"] = {}, user("someone")
    assert problem(goal)
