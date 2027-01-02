import http.client
import json
import time
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from factory import gate
from factory.gate import Outcome, Report, check, design_numbers, render
from factory.github import GitHub, GitHubError
from factory.policy import NEVER, Policy
from factory.tests.fakes import (
    HEAD,
    MERGE_BASE,
    REPO,
    FakeApp,
    FakeGitHub,
    changed,
    person,
    user,
)

POLICY = Policy.load()
FEATURE = "factory:feature-approved"
DESIGN = "[Design] A design"
AUTH = "src/api/app/modules/auth/auth.py"
FOLDERS = "### Folders\n\nsrc/api/app/modules/auth\ndeploy\n\n### Tests\n\nAll.\n"
FIX = "### Feature\n\nNone: it's a bug fix.\n\n" + FOLDERS
FOR_FEATURE = "### Feature\n\n#40\n\n" + FOLDERS
EARLIER, APPROVED_AT, LATER = (f"2026-12-27T0{hour}:49:45Z" for hour in (3, 4, 5))


def run(github: FakeGitHub, head: str = HEAD) -> Report:
    return check(github, POLICY, 30, head, wait=0)


def pull_with(*files: Any, **pull: Any) -> FakeGitHub:
    github = FakeGitHub()
    github.add_pull(30, list(files), **pull)
    return github


def story(
    body: str = "Design: #49\r\n\r\nCloses #50\r\n", design: int = 49
) -> FakeGitHub:
    """A guarded pull request for story #50 of a design, for feature #40.

    Story #51 waits for #50.
    """
    github = pull_with(changed(AUTH), changed("docs/plan.md"), body=body)
    github.closes[30] = [f"{REPO}#50"]
    github.add_issue(40, FEATURE)
    github.events[40][0]["created_at"] = EARLIER
    github.sub_issues[40] = [github.add_issue(design, title=DESIGN, body=FOR_FEATURE)]
    github.sub_issues[design] = [
        github.add_issue(n, locked=True, body=FOLDERS) for n in (50, 51)
    ]
    github.blocked_by[51] = [github.issues[50]]
    return github


def fix(**design: Any) -> FakeGitHub:
    """A guarded pull request for story #50 of design #12, for feature #40."""
    github = story("Design: #12\r\n\r\nCloses #50\r\n", design=12)
    github.issues[12] |= design
    return github


def close(github: FakeGitHub, number: int, reason: str = "completed") -> None:
    github.issues[number] |= {"state": "closed", "state_reason": reason}


def assert_passes(github: FakeGitHub) -> None:
    report = run(github)
    assert report.passed, report.problems


def assert_fails(github: FakeGitHub, problem: str) -> None:
    report = run(github)
    assert not report.passed
    assert problem in " ".join(report.problems)


def tier_3(*files: Any) -> FakeGitHub:
    github = FakeGitHub()
    github.add_pull(30, [changed("factory/gate.py"), *files])
    return github


@pytest.mark.parametrize("path", ["docs/plan.md", "src/web/src/features/index.js"])
def test_open_and_standard_work_needs_no_issue(path: str) -> None:
    assert run(pull_with(changed(path))).outcome is Outcome.OPEN


def test_highest_tier_decides() -> None:
    report = run(pull_with(changed("docs/plan.md"), changed(AUTH)))
    assert report.tier == 2
    assert report.outcome is Outcome.OWNER_DECIDES


def test_secrets_are_rejected_even_with_an_approved_design() -> None:
    github = fix()
    github.add_pull(30, [changed(".env", "added")], body="Design: #12")
    report = run(github)
    assert report.tier == NEVER
    assert not report.passed


# Tier 2


def test_approved_designs_of_both_kinds_pass() -> None:
    assert_passes(fix())
    assert_passes(story())


def test_the_report_shows_when_each_issue_was_approved_and_edited() -> None:
    github = story()
    github.edited[49] = EARLIER
    text = render(run(github))
    assert "Design #49: open, and filed by @lucusc." in text
    assert f"Feature #40: approved {EARLIER}, never edited." in text


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (None, set()),
        ("Design: #12", {12}),
        ("text\r\ndesign: #12\r\nDesign: #12\r\n", {12}),
        ("Design: #12\nDesign: #13", {12, 13}),
        ("See Design: #12", set()),
        ("Design: other/repo#12", set()),
        ("Closes #12", set()),
        ("Plan: #12", set()),
        ("<!-- example:\nDesign: #12\n-->\nDesign: #13", {13}),
        ("<!--\nDesign: #12", set()),
    ],
)
def test_reading_the_design_link(body: str | None, expected: set[int]) -> None:
    assert design_numbers(body) == expected


def test_a_pull_request_cannot_link_two_designs() -> None:
    github = fix()
    github.pulls[30]["body"] = "Design: #12\nDesign: #13"
    assert_fails(github, "it links 2 designs")


def test_open_work_follows_the_same_rules_if_it_links_a_design() -> None:
    github = story()
    github.files[30] = [changed("docs/plan.md")]
    assert_passes(github)
    github.issues[50]["locked"] = False
    assert_fails(github, "Story #50 isn't locked")
    github.issues[40]["labels"] = []
    assert_fails(github, "Feature #40 doesn't have")
    github.pulls[30]["body"] = "Part of #49"
    github.closes[30] = []
    assert_passes(github)


def test_nothing_passes_before_it_is_checked() -> None:
    assert not Report().passed


def test_the_outcome_says_who_approved_it() -> None:
    assert run(story()).outcome is Outcome.STORY
    github = story()
    github.files[30] = [changed("docs/plan.md")]
    assert run(github).outcome is Outcome.STORY
    github.issues[50]["locked"] = False
    assert run(github).outcome is None
    github.issues[40]["labels"] = []
    assert run(github).outcome is None


# No design


def test_guarded_work_without_a_design_is_the_owners_decision() -> None:
    report = run(pull_with(changed(AUTH), body="Tighten sign-in."))
    assert report.outcome is Outcome.OWNER_DECIDES
    text = render(report)
    assert "passed: no approved feature, so the owner decides" in text.lower()
    assert "**No approved feature covers this.**" in text
    assert "### Sign-in" in text


@pytest.mark.parametrize(
    "body",
    [
        "Design: 12",
        "Design : #12",
        "**Design:** #12",
        "- Design: #12",
        "Design: [#12](https://github.com/lucus-labs/wellspent/issues/12)",
        "Design: lucus-labs/wellspent#12",
        "Design: https://github.com/lucus-labs/wellspent/issues/12",
        "Design #12",
        "Designs: #12, #13",
        "Design: #12 and more",
        "Design 12",
        "_Design:_ #12",
        "__Design:__ #12",
        "1. Design: #12",
        "<b>Design:</b> #12",
        "Design: <https://github.com/lucus-labs/wellspent/issues/12>",
        "Design issue: #12",
        "Design number: 12",
        "Design: No. 12",
        "Design: GH-12",
        "Approved design: #12",
        "- [x] Design: #12",
        "## Design\n\n12\n",
        "Design: issue 12",
        "Design: #TBD",
        "## Design\r\n\r\n#12",
        "## Design and story\n\n- #12\n",
        "Design:\nhttps://github.com/lucus-labs/wellspent/issues/12",
    ],
)
def test_a_design_line_the_gate_cannot_read_fails(body: str) -> None:
    assert_fails(pull_with(changed(AUTH), body=body), "seems to name a design")
    # Work that never needs a design isn't held up by its wording.
    assert run(pull_with(changed("docs/plan.md"), body=body)).passed


@pytest.mark.parametrize(
    "body",
    [
        None,
        "Design: none",
        "## Design and story\n\n<!-- Design: 12 -->\nNeither.\n\n## Checks\n\n1. Ran.",
        "## Design\n\n1. Keep it short.",
        "Design: the layout has 12 columns.",
        "Designed in 2026: see #12.",
        "The design is in #12.",
    ],
)
def test_other_text_about_design_is_fine(body: str | None) -> None:
    report = run(pull_with(changed(AUTH), body=body))
    assert report.outcome is Outcome.OWNER_DECIDES, report.problems


def unlinked(path: str = AUTH, body: str = "Closes #50", **closed: Any) -> FakeGitHub:
    """A pull request that closes #50 without naming a design."""
    github = pull_with(changed(path), body=body)
    github.add_issue(50, **closed)
    return github


@pytest.mark.parametrize("path", [AUTH, "docs/plan.md", "tests/test_debts.py"])
@pytest.mark.parametrize(
    ("closed", "kind"),
    [
        ({"title": "[Story] Add a debt"}, "story"),
        ({"title": "[Design] Debts"}, "design"),
        ({"title": "[Feature] Debts"}, "feature"),
        ({"title": "[Epic] Debts"}, "epic"),
        ({"title": " [ story ]Add a debt"}, "story"),
        ({"title": "[\u017ftory] Add a debt"}, "story"),
        ({"title": "Debts", "labels": [{"name": FEATURE}]}, "feature"),
    ],
)
def test_closing_planned_work_needs_its_design(
    path: str, closed: dict[str, Any], kind: str
) -> None:
    github = unlinked(path, **closed)
    assert_fails(github, f"would close {kind} #50. Work on those needs")
    github.pulls[30]["body"] = "Part of #50"
    assert_passes(github)


@pytest.mark.parametrize(
    "parent",
    [
        {"title": "[Design] Debts"},
    ],
)
def test_a_story_is_known_by_its_place_under_a_design(parent: dict[str, Any]) -> None:
    github = unlinked(title="Add a debt")
    assert_passes(github)
    github.add_issue(49, **parent)
    github.sub_issues[49] = [github.issues[50]]
    assert_fails(github, "would close story #50")


@pytest.mark.parametrize("closed", ["[Fix] Story order", "Story: add a debt"])
def test_ordinary_issues_can_be_closed_without_a_design(closed: str) -> None:
    github = unlinked(title=closed)
    github.add_issue(39, title="[Epic] Debts")
    github.sub_issues[39] = [github.issues[50]]
    assert run(github).outcome is Outcome.OWNER_DECIDES


@pytest.mark.parametrize(
    "place",
    ["branch", "title", "body", "short name", "hidden", "commit", "sidebar", "link"],
)
def test_every_way_of_closing_planned_work_counts(place: str) -> None:
    github = unlinked(body="", title="[Story] Add a debt")
    pull = github.pulls[30]
    if place == "branch":
        pull["head"]["ref"], pull["title"] = "fixes", "#50 add a debt"
    elif place == "title":
        pull["title"] = "Fix #50"
    elif place == "body":
        pull["body"] = "resolves: lucus-labs/wellspent#50"
    elif place == "short name":
        pull["body"] = "Closes wellspent#50"
    elif place == "hidden":
        pull["body"] = "<!-- closes #50 -->"
    elif place == "commit":
        github.commits = ["Add a debt\n\nCloses #50"]
    elif place == "sidebar":
        github.closes[30] = [f"{REPO}#50"]
    else:
        pull["body"] = f"Closes https://github.com/{REPO}/issues/50"
    assert_fails(github, "would close story #50")


OLD_NAME_TEXTS = [
    "Closes lucusc/wellspent#{}",
    "fixes: Lucusc/Wellspent#{}",
    "Resolves https://github.com/lucusc/wellspent/issues/{}",
    "Closes [the issue](https://github.com/lucusc/wellspent/issues/{})",
]


@pytest.mark.parametrize("text", OLD_NAME_TEXTS)
@pytest.mark.parametrize("place", ["title", "body", "commit"])
def test_the_repositorys_old_name_still_means_this_one(text: str, place: str) -> None:
    def write(github: FakeGitHub, number: int) -> FakeGitHub:
        if place == "commit":
            github.commits.append(text.format(number))
        else:
            github.pulls[30][place] += f"\n\n{text.format(number)}"
        return github

    planned = unlinked(body="", title="[Story] Add a debt")
    assert_fails(write(planned, 50), "would close story #50")
    assert_fails(write(story(), 49), "would also close #49")
    assert_passes(write(story(), 50))


@pytest.mark.parametrize("name", ["xlucusc/wellspent", "lucusc/wellspent-2"])
def test_only_the_whole_old_name_counts(name: str) -> None:
    github = story()
    github.commits.append(f"Closes {name}#50")
    assert_fails(github, f"would also close {name}#50")


def test_github_gets_time_to_update_what_a_pull_request_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    github = unlinked(body="Part of #50", title="[Story] Add a debt")
    answers = [{f"{REPO}#50"}, set[str]()]
    monkeypatch.setattr(github, "issues_closed_by", lambda _: answers.pop(0))
    assert_passes(github)
    assert not answers


def test_closing_an_issue_that_does_not_exist_says_what_to_fix() -> None:
    github = unlinked()
    github.failing = "/issues/50"
    with pytest.raises(GitHubError) as error:
        run(github)
    text = render(gate.unfinished(error.value))
    assert "seems to close issue 50, which GitHub did not return" in text


def test_a_long_line_does_not_hold_up_the_gate() -> None:
    start = time.monotonic()
    assert_passes(unlinked(body="fix" + "_" * 60_000))
    assert time.monotonic() - start < 15


def test_other_repositories_and_pull_requests_do_not_count() -> None:
    github = unlinked(body="Fixes other/repo#50", title="[Story] Add a debt")
    assert_passes(github)
    github = unlinked(title="[Story] Add a debt", pull_request={})
    assert_passes(github)


@pytest.mark.parametrize("failing", ["/issues/50", "/graphql", "/compare/"])
@pytest.mark.parametrize("path", [AUTH, "docs/plan.md"])
def test_a_missing_answer_without_a_design_fails(path: str, failing: str) -> None:
    github = unlinked(path, title="Add a debt")
    github.add_issue(49)
    github.sub_issues[49] = [github.issues[50]]
    assert_passes(github)
    github.failing = failing
    with pytest.raises(GitHubError):
        run(github)


@pytest.mark.parametrize(
    "answer",
    [
        {
            "data": {"repository": {"issue": {"parent": None}}},
            "errors": [{"message": "Resource not accessible"}],
        },
        None,
        {"errors": [{"message": "No access"}], "data": {"repository": {"issue": None}}},
        {"data": {"repository": {"issue": None}}},
        {"data": {"repository": {"issue": {}}}},
        {"data": {"repository": {"issue": {"parent": {"title": "[Design] Debts"}}}}},
        {
            "data": {
                "repository": {
                    "issue": {
                        "parent": {
                            "title": "Debts",
                            "labels": {"totalCount": 2, "nodes": [{"name": "bug"}]},
                        }
                    }
                }
            }
        },
    ],
)
def test_not_knowing_an_issues_parent_fails(
    monkeypatch: pytest.MonkeyPatch, answer: Any
) -> None:
    github = unlinked(title="Add a debt")
    real = github.request

    def request(method: str, path: str, body: Any = None) -> Any:
        return answer if "parent" in str(body) else real(method, path, body)

    monkeypatch.setattr(github, "request", request)
    with pytest.raises(GitHubError, match="what #50 is part of"):
        run(github)


# Approval. Each rule covers a design and the feature it names. The last value is a
# time when approving that issue again is still in the right order.

BOTH = pytest.mark.parametrize(
    ("number", "label", "again"),
    [(40, FEATURE, "2026-12-27T04:00:00Z")],
)


@BOTH
def test_editing_after_approval_voids_it(number: int, label: str, again: str) -> None:
    github = story()
    github.edited[number] = "2026-12-27T03:00:00Z"
    assert_passes(github)
    # The same second doesn't show which came first.
    for edited in (github.events[number][0]["created_at"], LATER):
        github.edited[number] = edited
        assert_fails(github, f"#{number} was edited after it was approved")
    github.edited[number] = "2026-12-27T03:59:59Z"
    github.events[number].append(github.event("labeled", again, label))
    assert_passes(github)


@BOTH
@pytest.mark.parametrize("event", ["renamed", "closed", "reopened"])
def test_renaming_closing_or_reopening_voids_approval(
    number: int, label: str, again: str, event: str
) -> None:
    github = story()
    approved_at = github.events[number][0]["created_at"]
    github.events[number].append(github.event(event, approved_at))
    assert_fails(github, f"#{number} doesn't count")
    github.events[number].append(github.event("labeled", again, label))
    assert_passes(github)


@BOTH
def test_only_the_owner_approves(number: int, label: str, again: str) -> None:
    github = story()
    github.events[number].append(github.event("labeled", again, label, "Copilot"))
    assert_fails(github, f"#{number} doesn't count")


@BOTH
@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"state": "closed"}, "is closed"),
        ({"labels": []}, "label yet"),
        ({"pull_request": {}}, "is a pull request"),
        ({"user": user("Copilot")}, "wasn't filed from @lucusc's account"),
        ({"user": None}, "wasn't filed from @lucusc's account"),
    ],
)
def test_what_the_owner_approves_is_their_own_open_labeled_issue(
    number: int, label: str, again: str, change: dict[str, Any], problem: str
) -> None:
    github = story()
    github.issues[number] |= change
    assert_fails(github, problem)


@pytest.mark.parametrize("approved_at", [APPROVED_AT, LATER])
def test_approving_a_feature_again_needs_nothing_from_its_design(
    approved_at: str,
) -> None:
    github = story()
    github.events[40].append(github.event("labeled", approved_at, FEATURE))
    assert_passes(github)


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"state": "closed"}, "Design #49 is closed"),
        ({"pull_request": {}}, "is a pull request"),
        ({"user": user("Copilot")}, "Design #49 wasn't filed from @lucusc's account"),
        ({"user": None}, "Design #49 wasn't filed from @lucusc's account"),
        ({"body": "Just do it."}, "Design #49"),
    ],
)
def test_a_design_needs_no_approval_but_must_be_open_readable_and_the_owners(
    change: dict[str, Any], problem: str
) -> None:
    github = story()
    assert github.issues[49]["labels"] == []
    github.issues[49] |= change
    assert_fails(github, problem)


def test_a_design_without_a_feature_is_refused() -> None:
    github = pull_with(changed(AUTH), body="Design: #12")
    github.add_issue(12, title=DESIGN, body=FIX)
    assert_fails(github, "Design #12 doesn't name a feature")


def test_a_design_must_be_a_sub_issue_of_the_feature_it_names() -> None:
    github = story()
    github.add_issue(41)
    github.sub_issues[41], github.sub_issues[40] = github.sub_issues[40], []
    assert_fails(github, "isn't a sub-issue of it")
    # An issue in another repository can have the same number.
    github.sub_issues[40] = [{"id": 7, "number": 49}]
    assert_fails(github, "isn't a sub-issue of it")


# Other approved designs


def folders(*paths: str) -> str:
    listed = "\n".join(f"- `{path}`" for path in paths)
    return f"### Feature\n\nNone: it's a fix.\n\n### Folders\n\n{listed}\n"


def test_designs_with_features_can_be_open_together() -> None:
    github = story()
    github.add_issue(41, FEATURE)
    github.add_issue(60, title=DESIGN, body=FOR_FEATURE.replace("#40", "#41"))
    github.add_issue(12, title=DESIGN, body=FOR_FEATURE)
    assert_passes(github)


@pytest.mark.parametrize(
    ("theirs", "shared"),
    [
        (["deploy"], "`deploy`"),
        (["deploy/tests"], "`deploy/tests`"),
        (["src/api"], "`src/api/app/modules/auth`"),
        (["src/api", "deploy", "scripts"], "`deploy`, `src/api/app/modules/auth`"),
    ],
)
@pytest.mark.parametrize("start", [story, fix])
def test_shared_paths_are_noted_and_never_block(
    start: Any, theirs: list[str], shared: str
) -> None:
    github = start()
    github.add_issue(60, title=DESIGN, body=folders(*theirs))
    assert_passes(github)
    assert f"Open design #60 also covers {shared}. Check" in render(run(github))


@pytest.mark.parametrize(
    "change",
    [
        {"body": folders("deployment", "src/api/app/modules/authority")},
        {"state": "closed"},
        {"pull_request": {}},
    ],
)
def test_nothing_is_noted_without_an_open_approved_design_that_overlaps(
    change: dict[str, Any],
) -> None:
    github = fix()
    github.add_issue(60, title=DESIGN, **{"body": folders("deploy")} | change)
    assert_passes(github)
    assert "#60" not in render(run(github))


@pytest.mark.parametrize("missing", [False, True])
def test_a_design_the_gate_cannot_read_is_noted_and_never_blocks(
    monkeypatch: pytest.MonkeyPatch, missing: bool
) -> None:
    github = fix()
    github.add_issue(60, title=DESIGN, body="Just do it.")
    if missing:
        shown = github.shown
        monkeypatch.setattr(
            github, "shown", lambda i: i if i["number"] == 60 else shown(i)
        )
    assert_passes(github)
    assert "Couldn't read the Folders of open design #60" in render(run(github))


def for_feature(*paths: str) -> str:
    return folders(*paths).replace("None: it's a fix.", "#40")


def test_a_storys_files_are_shown_apart_from_the_rest_of_its_design() -> None:
    github = story()
    auth = "src/api/app/modules/auth"
    github.issues[49]["body"] = for_feature(auth, "deploy", "scripts/a.py")
    github.issues[50]["body"] = folders("docs", f"{auth}/routes.py", "deploy")
    github.files[30] = [changed(f"{auth}/routes.py"), changed("docs/plan.md")]
    assert_passes(github)
    text = render(run(github))
    assert f"Story #50 covers, from design #49: `deploy`, `{auth}/routes.py`\n" in text
    assert (
        "Design #49 also covers these, which story #50 doesn't list in full: "
        f"`{auth}`, `scripts/a.py`\n"
    ) in text
    assert "This changes guarded files" not in text
    assert "Design #49 covers" not in text


def test_a_story_that_covers_all_its_design_lists_has_no_second_list() -> None:
    github = story()
    github.issues[50]["body"] = github.issues[49]["body"]
    assert_passes(github)
    text = render(run(github))
    assert "Story #50 covers, from design #49: `" in text
    assert "also covers these" not in text


def test_guarded_files_that_only_the_design_lists_fail() -> None:
    github = story()
    github.issues[50]["body"] = folders("docs")
    assert_fails(github, "aren't in a folder that story #50 listed when it was locked")
    assert f"`{AUTH}`" in " ".join(run(github).problems)


def test_a_storys_folders_that_cant_be_read_fail() -> None:
    github = story()
    github.issues[50]["body"] = "Just do it."
    assert_fails(github, "Story #50")
    assert "Design #49 covers: `" in render(run(github))


def test_a_design_edited_to_list_more_does_not_widen_the_story() -> None:
    github = story()
    github.issues[49]["body"] = for_feature("src/api/app/modules/auth", "scripts")
    github.issues[50]["body"] = folders("src/api/app/modules/auth")
    github.files[30] = [changed(AUTH), changed("scripts/build.sh")]
    github.edited[49] = LATER
    assert_fails(
        github,
        "aren't in a folder that story #50 listed when it was locked: `scripts/build.sh`",
    )


def test_a_story_edited_after_it_was_locked_fails() -> None:
    github = story()
    github.edited[50] = LATER
    assert_fails(github, "Story #50 was edited after it was locked")


def test_a_story_edited_before_it_was_locked_passes() -> None:
    github = story()
    github.edited[50] = EARLIER
    assert_passes(github)


def test_a_story_unlocked_again_fails() -> None:
    github = story()
    github.events[50].append(github.event("unlocked", LATER))
    github.issues[50]["locked"] = False
    assert_fails(github, "Story #50 isn't locked")


def test_a_lock_by_someone_else_does_not_count() -> None:
    github = story()
    github.edited[50] = EARLIER
    github.events[50] = [github.event("locked", LATER, actor="someone-else")]
    assert_fails(github, "Story #50 isn't locked by @lucusc")


def test_a_lock_shown_as_the_organization_counts_for_an_owner_story() -> None:
    """The Actions token sees the organization as who locked, not the person."""
    github = story()
    github.edited[50] = EARLIER
    github.events[50] = [github.event("locked", LATER, actor="lucus-labs")]
    assert_passes(github)


def test_a_lock_shown_as_the_organization_fails_if_the_owner_didnt_file_it() -> None:
    github = story()
    github.edited[50] = EARLIER
    github.issues[50]["user"] = {"login": "someone-else"}
    github.events[50] = [github.event("locked", LATER, actor="lucus-labs")]
    assert_fails(github, "Story #50 wasn't filed from @lucusc's account")


def test_a_story_locked_again_after_an_edit_passes() -> None:
    github = story()
    github.edited[50] = LATER
    github.events[50].append(github.event("locked", "2026-12-27T06:00:00Z"))
    assert_passes(github)


def test_every_other_design_is_checked_but_not_the_pull_requests_own() -> None:
    github = fix()
    github.add_issue(60, title=DESIGN, body=folders("scripts"))
    github.add_issue(61, title=DESIGN, body="Just do it.")
    github.add_issue(62, title=DESIGN, body=folders("deploy"))
    github.add_issue(63, title=DESIGN, body=folders("deploy/tests"))
    assert_passes(github)
    text = render(run(github))
    assert "Couldn't read the Folders of open design #61" in text
    assert "Open design #62 also covers" in text
    assert "Open design #63 also covers" in text
    assert "Open design #12" not in text


def test_failing_to_list_other_designs_never_blocks() -> None:
    github = fix()
    github.failing = "/issues?state=open"
    assert_passes(github)
    assert "Couldn't check whether other open designs" in render(run(github))


def test_another_designs_folders_do_not_count() -> None:
    github = fix()
    github.add_issue(60, title=DESIGN, body=folders("scripts"))
    github.files[30] = [changed("scripts/build.sh")]
    assert_fails(github, "aren't in a folder that story #50 listed")


# Folders


@pytest.mark.parametrize(
    "outside",
    [
        changed("scripts/build.sh"),
        changed("src/api/app/modules/authority/x.py", "added"),
        changed("src/engine/projection.py", "removed"),
        changed(AUTH, "renamed", "src/engine/projection.py"),
        changed("docs/projection.md", "renamed", "src/engine/projection.py"),
        changed("src/api/app/features/debts/package.json", "added"),
    ],
)
@pytest.mark.parametrize("start", [story, fix])
def test_guarded_files_outside_the_designs_folders_fail(
    start: Any, outside: Any
) -> None:
    github = start()
    github.files[30] = [changed(AUTH), outside]
    named = outside.get("previous_filename", outside["filename"])
    assert_fails(github, f"when it was locked: `{named}`. Move them out")


def test_open_files_outside_the_designs_folders_pass() -> None:
    github = fix()
    new_test = changed("src/engine/tests/test_new.py", "added")
    github.files[30] = [changed(AUTH), changed("docs/plan.md"), new_test]
    assert_passes(github)


@pytest.mark.parametrize("heading", ["Feature", "Folders"])
def test_a_design_with_unclear_text_fails(heading: str) -> None:
    github = fix(body=FIX.replace(heading, "Other"))
    assert_fails(github, f"exactly one `### {heading}` heading")


# What merging closes


@pytest.mark.parametrize(
    "line",
    [
        "",
        "This closes #50",
        "<!--\nCloses #50\n-->",
        "Closes #50\nCloses #51",
        "Closes #50, closes #51",
        "Part of #50",
    ],
)
def test_a_design_with_a_feature_needs_exactly_one_story(line: str) -> None:
    assert_fails(story(f"Design: #49\n{line}"), "must close exactly one")


@pytest.mark.parametrize("number", [39, 40, 49, 52])
def test_the_closed_issue_must_be_the_designs_story(number: int) -> None:
    """Not the epic, the feature, the design itself, or another design's story."""
    github = story(f"Design: #49\nCloses #{number}")
    github.closes[30] = [f"{REPO}#{number}"]
    github.add_issue(39)
    github.sub_issues[39] = [github.issues[40]]
    github.add_issue(60)
    github.sub_issues[60] = [github.add_issue(52, locked=True)]
    problem = f"#{number} isn't a story linked to design #49"
    assert_fails(github, problem)
    # An issue in another repository can have the same number.
    github.sub_issues[49].append({"id": 7, "number": number})
    assert_fails(github, problem)


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"locked": False}, "isn't locked"),
        ({"state": "closed"}, "already closed"),
        ({"user": user("Copilot")}, "wasn't filed from @lucusc's account"),
    ],
)
def test_a_story_must_be_open_locked_and_the_owners(
    change: dict[str, Any], problem: str
) -> None:
    github = story()
    github.issues[50] |= change
    assert_fails(github, problem)


def test_a_story_waits_its_turn() -> None:
    github = story("Design: #49\nCloses #51")
    github.closes[30] = [f"{REPO}#51"]
    assert_fails(github, "waits for #50")
    close(github, 50, "not_planned")
    assert_fails(github, "waits for #50")
    close(github, 50)
    assert_passes(github)


@pytest.mark.parametrize(
    "text",
    [
        "Closes #49",
        "fixed: #49",
        "Resolves\n#49",
        "FIX lucus-labs/wellspent#49",
        "closes GH-49",
        "closes https://github.com/lucus-labs/wellspent/issues/49",
        "Closes [#49](https://example.invalid)",
        "Closes **#49**",
        "_Closes #49_",
        "Close [fix #49](https://github.com/lucus-labs/wellspent/issues/50)",
        "Closes [the design](https://github.com/lucus-labs/wellspent/issues/49)",
        "Closes [#50](https://github.com/lucus-labs/wellspent/issues/49)",
        "Closes **[#50](<https://github.com/lucus-labs/wellspent/issues/49>)**",
    ],
)
@pytest.mark.parametrize("place", ["title", "body", "commit"])
def test_nothing_but_the_story_may_close(text: str, place: str) -> None:
    github = story()
    if place == "commit":
        # Far enough down that the first page doesn't show it.
        github.commits = ["Do the work"] * 120 + [f"Finish\n\n{text}"]
    else:
        github.pulls[30][place] += f"It {text}"
    assert_fails(github, "would also close #49")


@pytest.mark.parametrize(
    "text", ["Closes octo/other#50", "Fixes https://github.com/octo/other/issues/50"]
)
@pytest.mark.parametrize("place", ["title", "commit"])
def test_the_same_number_in_another_repository_is_not_the_story(
    text: str, place: str
) -> None:
    github = story()
    if place == "commit":
        github.commits.append(text)
    else:
        github.pulls[30]["title"] = text
    assert_fails(github, "would also close octo/other#50")


def test_a_closing_word_can_reach_the_next_text_when_merging() -> None:
    github = story()
    github.pulls[30]["head"]["ref"] = "fix"
    github.pulls[30]["title"] = "#49 sign-in"
    assert_fails(github, "would also close #49")
    github = story()
    github.commits = ["Tidy up what this closes", "#49 sign-in"]
    assert_fails(github, "would also close #49")
    github = story()
    github.author = person("Fixes #49")
    assert_fails(github, "would also close #49")
    github = story()
    github.commits = ["Closes lucus-labs#49"]
    assert_fails(github, "would also close lucus-labs#49")


def test_mentioning_the_design_is_fine() -> None:
    github = story()
    github.pulls[30]["title"] = "Fix sign-in (#49)"
    github.pulls[30]["body"] += "Part of #49. See the fix in #49."
    github.commits = ["Start #49\n\nCloses #50", "Fix lucus-labs/wellspent#50"]
    assert_passes(github)


@pytest.mark.parametrize(
    "extra", [f"{REPO}#40", f"{REPO}#49", f"{REPO}#51", "octo/other#50"]
)
def test_issues_linked_by_hand_count_as_closed(extra: str) -> None:
    github = story()
    github.closes[30].append(extra)
    assert_fails(github, "would also close")


def test_github_must_agree_that_the_story_closes() -> None:
    github = story("Design: #49\n```\nCloses #50\n```")
    github.closes[30] = []
    assert_fails(github, "GitHub doesn't show this closing #50")


@pytest.mark.parametrize(
    "failing", ["/sub_issues", "/blocked_by", "per_page=100&page=1"]
)
def test_a_missing_answer_about_a_story_fails(failing: str) -> None:
    github = story()
    github.failing = failing
    with pytest.raises(gate.GitHubError):
        run(github)


def test_an_incomplete_answer_about_a_story_fails() -> None:
    github = story()
    github.unlisted = 1  # A commit GitHub counts but doesn't list.
    with pytest.raises(gate.GitHubError):
        run(github)
    github.unlisted, github.commits = 0, []
    with pytest.raises(gate.GitHubError):
        run(github)
    github = story()
    del github.author["email"]
    with pytest.raises(gate.GitHubError):
        run(github)
    for summary in ({"total_blocked_by": 1}, {}, None):
        github = story()
        github.issues[50]["issue_dependencies_summary"] = summary
        with pytest.raises(gate.GitHubError):
            run(github)


# Tier 3


def test_owner_approves_the_exact_commit() -> None:
    github = tier_3()
    report = run(github)
    assert not report.passed
    assert report.outcome is None
    assert f"`/factory-approve {HEAD}`" in render(report)
    github.add_comment(30, f"/factory-approve {HEAD}\r\n")
    assert run(github).outcome is Outcome.OWNER_COMMIT


def test_a_new_commit_voids_tier_3_approval() -> None:
    github = tier_3()
    github.add_comment(30, f"/factory-approve {HEAD}")
    newer = "a" * 40
    github.pulls[30]["head"]["sha"] = newer
    assert not run(github, newer).passed


@pytest.mark.parametrize(
    "comment",
    [
        {"user": {"login": "Copilot"}},
        {"user": None},
        {"updated_at": "2026-12-27T06:05:00Z"},
    ],
)
def test_other_or_edited_comments_do_not_approve(comment: dict[str, Any]) -> None:
    github = tier_3()
    github.add_comment(30, f"/factory-approve {HEAD}", **comment)
    assert not run(github).passed


def test_an_edit_in_the_same_second_does_not_approve() -> None:
    github = tier_3()
    github.add_comment(30, f"/factory-approve {HEAD}")
    github.edited["comment-30"] = "2026-12-27T06:00:00Z"
    assert not run(github).passed


@pytest.mark.parametrize("text", [f"/factory-approve {HEAD[:10]}", f"Not yet: {HEAD}"])
def test_approval_must_be_the_exact_line(text: str) -> None:
    github = tier_3()
    github.add_comment(30, text)
    assert not run(github).passed


def test_tier_3_changes_need_their_own_pull_request() -> None:
    github = tier_3(changed("docs/plan.md"))
    github.add_comment(30, f"/factory-approve {HEAD}")
    assert not run(github).passed


# Incomplete or untrusted input


@pytest.mark.parametrize("repo", [None, {"full_name": "stranger/wellspent"}])
def test_forks_are_rejected(repo: dict[str, str] | None) -> None:
    head = {"sha": HEAD, "ref": "work", "repo": repo}
    github = pull_with(changed("docs/plan.md"), head=head)
    report = run(github)
    assert not report.passed
    assert "fork" in render(report)


def test_changes_are_read_from_exact_commits() -> None:
    github = pull_with(changed(AUTH))
    assert run(github).tier == 2
    assert not any(path.endswith("/files") for _, path in github.sent)


@pytest.mark.parametrize(
    ("old", "new"), [(AUTH, "docs/auth.md"), ("docs/auth.md", AUTH)]
)
def test_both_ends_of_a_move_count(old: str, new: str) -> None:
    report = run(pull_with(changed(new, "renamed", old)))
    assert report.tier == 2
    assert {change.path for _, change in report.files} == {old, new}


def test_changing_only_a_files_mode_counts() -> None:
    script = changed("scripts/build.sh", "unchanged")
    assert run(pull_with(changed("docs/plan.md"), script)).tier == 0
    executable = script | {"mode": "100755"}
    assert run(pull_with(changed("docs/plan.md"), executable)).tier == 2


def test_a_submodule_counts() -> None:
    submodule = changed("src/engine/vendored", "added") | {"mode": "160000"}
    assert run(pull_with(changed("docs/plan.md"), submodule)).tier == 2


def test_only_a_new_test_file_is_open() -> None:
    path = "src/engine/tests/test_new_case.py"
    assert run(pull_with(changed(path, "added"))).tier == 0
    assert run(pull_with(changed(path))).tier == 2


@pytest.mark.parametrize("commit", [MERGE_BASE, HEAD])
def test_an_incomplete_file_list_fails(commit: str) -> None:
    github = pull_with(changed("docs/plan.md"))
    github.truncated = commit
    with pytest.raises(gate.GitHubError):
        run(github)


def test_a_file_listed_twice_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    github = pull_with(changed("docs/plan.md"))
    item = {"path": "a", "mode": "100644", "type": "blob", "sha": "0" * 40}
    tree = {"truncated": False, "tree": [item, item | {"sha": "1" * 40}]}
    monkeypatch.setattr(github, "_tree", lambda commit: tree)
    with pytest.raises(gate.GitHubError):
        run(github)


def test_every_page_of_comments_is_read() -> None:
    github = tier_3()
    for _ in range(150):
        github.add_comment(30, "Looks good.")
    assert not run(github).passed
    github.add_comment(30, f"/factory-approve {HEAD}")
    assert run(github).passed


def test_only_pull_requests_into_main_are_checked() -> None:
    decoy = {"ref": "decoy", "repo": {"full_name": REPO}}
    assert not run(pull_with(changed("docs/plan.md"), base=decoy)).passed


def test_a_newer_commit_fails_the_older_check() -> None:
    assert not run(pull_with(changed("docs/plan.md")), "b" * 40).passed


@pytest.mark.parametrize(
    "failing",
    ["/git/ref/", "/compare/", "/git/trees/", "/events", "/graphql"],
)
def test_api_errors_fail_the_check(
    failing: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = fix()
    event = tmp_path / "event.json"
    event.write_text(
        json.dumps(
            {
                "action": "opened",
                "number": 30,
                "pull_request": {"number": 30, "head": {"sha": HEAD}},
            }
        )
    )
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setattr(GitHub, "from_environment", lambda: github)
    monkeypatch.setattr(gate, "sign_in", lambda *_: FakeApp())
    assert gate.main() == 0
    github.failing = failing
    assert gate.main() == 1
    assert "Couldn't finish the check" in capsys.readouterr().out


def test_an_answer_cut_short_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def cut_short(*_: Any, **__: Any) -> Any:
        raise http.client.IncompleteRead(b"[")

    monkeypatch.setattr(urllib.request, "urlopen", cut_short)
    with pytest.raises(gate.GitHubError, match="IncompleteRead"):
        GitHub("token", REPO, "https://api.invalid").get_all("/issues")


def test_missing_edit_data_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    github = GitHub("token", REPO, "https://api.invalid")
    answers: list[Any] = [
        None,
        {"data": {"repository": None, "node": {}}},
        {"data": {"repository": {"issue": {"lastEditedAt": None}}}, "errors": [{}]},
    ]
    for answer in answers:
        monkeypatch.setattr(github, "request", lambda *_, answer=answer: answer)
        with pytest.raises(gate.GitHubError):
            github.issue_last_edited(12)
        with pytest.raises(gate.GitHubError):
            github.comment_last_edited("comment-30")


def test_an_incomplete_list_of_closed_issues_is_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    github = GitHub("token", REPO, "https://api.invalid")
    node = {"number": 50, "repository": {"nameWithOwner": REPO}}

    def answer(count: int, *nodes: Any) -> dict[str, Any]:
        found = {"totalCount": count, "nodes": list(nodes)}
        return {
            "data": {"repository": {"pullRequest": {"closingIssuesReferences": found}}}
        }

    answers: list[Any] = [
        None,
        {"data": {"repository": {"pullRequest": None}}},
        answer(1, node) | {"errors": [{}]},
        answer(2, node),
        answer(1, None),
    ]
    for item in [answer(1, node), *answers]:
        monkeypatch.setattr(github, "request", lambda *_, item=item: item)
        if item not in answers:
            assert github.issues_closed_by(30) == {f"{REPO}#50"}
            continue
        with pytest.raises(gate.GitHubError):
            github.issues_closed_by(30)


def test_file_names_cannot_inject_commands_or_markdown() -> None:
    name = "x/a\n::error::`[click](https://bad.invalid)` <b>é</b>"
    text = render(run(pull_with(changed(name))))
    assert "\n::" not in text
    assert "https:" not in text
    assert "<b>" not in text


# The andon cord


def test_a_stopped_feature_fails_its_story() -> None:
    github = story()
    github.add_comment(40, "/factory-stop hold on")
    assert_fails(github, "Feature #40 is stopped")


def test_a_stopped_pull_request_or_line_fails() -> None:
    github = story()
    github.add_comment(30, "/factory-stop wrong")
    assert_fails(github, "This pull request is stopped")
    github = story()
    github.add_issue(1)
    github.add_comment(1, "/factory-stop all")
    assert_fails(github, "The factory is paused")


def test_a_strangers_stop_does_not_fail_a_story() -> None:
    github = story()
    github.add_comment(40, "/factory-stop hold on", user={"login": "stranger"})
    assert_passes(github)


def test_a_story_that_changes_factory_files_stops() -> None:
    github = FakeGitHub()
    github.add_pull(30, [changed("factory/gate.py")], body="Design: #49")
    github.add_issue(49, title=DESIGN)
    assert_fails(github, "Automatic stop")


def feature_story(body: str = "Design: #40\r\n\r\nCloses #50\r\n") -> FakeGitHub:
    """A guarded pull request for story #50, filed directly under feature #40."""
    github = pull_with(changed(AUTH), changed("docs/plan.md"), body=body)
    github.closes[30] = [f"{REPO}#50"]
    github.add_issue(40, FEATURE, title="[Feature] A feature")
    github.events[40][0]["created_at"] = EARLIER
    github.sub_issues[40] = [
        github.add_issue(n, locked=True, body=FOLDERS) for n in (50, 51)
    ]
    github.blocked_by[51] = [github.issues[50]]
    return github


def test_a_story_directly_under_an_approved_feature_passes() -> None:
    github = feature_story()
    report = run(github)
    assert report.passed, report.problems
    assert report.outcome is Outcome.STORY
    assert "Feature #40 has no design" in render(report)


def test_a_story_under_a_feature_is_still_limited_to_its_locked_folders() -> None:
    github = feature_story()
    github.issues[50]["body"] = folders("docs")
    assert_fails(github, "aren't in a folder that story #50 listed when it was locked")


def test_a_story_under_an_unapproved_or_edited_feature_fails() -> None:
    github = feature_story()
    github.issues[40]["labels"] = []
    assert_fails(github, "doesn't have the `factory:feature-approved` label")
    github = feature_story()
    github.edited[40] = LATER
    assert_fails(github, "was edited after it was approved")


def test_a_story_must_be_linked_to_the_feature_it_names() -> None:
    github = feature_story()
    github.sub_issues[40] = []
    assert_fails(github, "#50 isn't a story linked to feature #40")


def test_a_stopped_feature_stops_its_direct_story() -> None:
    github = feature_story()
    github.issues[40]["labels"].append({"name": POLICY.labels["stop"]})
    github.events[40].append(
        github.event("labeled", LATER, label=POLICY.labels["stop"])
    )
    assert_fails(github, "Feature #40 is stopped")
