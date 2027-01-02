"""What could merge by itself, and what waits for the owner."""

import base64
import copy
import hashlib
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from factory import merge
from factory.gate import Outcome
from factory.github import GitHub, GitHubError
from factory.merge import ReadOnlyGitHub, decide, decide_all, render, stop_reasons
from factory.merge_evidence import ux_problem
from factory.merge_files import FileCheck, changed_lines, file_problems
from factory.policy import POLICY_FILE, Change, MergeRules, Policy, SettingsError
from factory.tests.fakes import HEAD, MAIN, MERGE_BASE, REPO, FakeGitHub, user

DATA = json.loads(POLICY_FILE.read_text("utf-8"))
POLICY = Policy.load()
RULES = POLICY.merge_rules()

UX = """## UX review

Tick everything this changes.

- [ ] Wording about money
- [ ] Navigation
- [ ] New required fields
- [ ] Actions that delete or can't be undone
- [x] None of these

## Checks
"""
IMAGE = "![After](https://github.com/user-attachments/assets/1)"
QA = f"""/qa-passed {HEAD}
Builds: nothing planned
Small screens: passed. It fits at 360 pixels.
Reviewer: passed
Security reviewer: not needed. Only a color changed.
Screenshots:
{IMAGE}"""

STYLE = "src/web/src/styles/style.css"
STYLE_TEST = "src/web/src/styles/style.test.js"
SHELL = "src/web/src/features/shell/"
PLAN = "src/web/src/features/plan/"
OLD = ":root {\n  --input: #bacbc4;\n}\n"
NEW = ":root {\n  --input: #718a80;\n}\n"


def blob(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()


def ci_run(number: int, event: str, commit: str, branch: str) -> dict[str, Any]:
    return {
        "id": number,
        "path": ".github/workflows/ci.yml",
        "event": event,
        "head_sha": commit,
        "head_branch": branch,
        "head_repository": {"full_name": REPO},
        "status": "completed",
        "conclusion": "success",
    }


def ci_jobs(*skipped: str) -> list[dict[str, Any]]:
    return [
        {"name": name, "conclusion": "skipped" if name in skipped else "success"}
        for name in POLICY.required_checks
    ]


class MergeFake(FakeGitHub):
    """Adds file contents and CI jobs, and starts with a pull request that could merge."""

    def __init__(self) -> None:
        super().__init__()
        self.old = {STYLE: OLD, "README.md": "Hello\n"}
        self.new = self.old | {STYLE: NEW}
        self.merge_base = MAIN
        self.pull = self.add_pull(7, [], body=UX)
        self.runs = [
            ci_run(1, "pull_request", HEAD, "work"),
            ci_run(2, "push", MAIN, "main"),
        ]
        self.requests_left_now: Any = 1000
        self.jobs = {
            1: ci_jobs(),
            2: ci_jobs("Clean-clone build", "Dependency review"),
        }
        self.add_comment(7, QA)

    def request(self, method: str, path: str, body: Any = None) -> Any:
        answer: Any
        if "/git/blobs/" in path:
            texts = {
                blob(text): text for text in [*self.old.values(), *self.new.values()]
            }
            text = texts[path.rsplit("/", 1)[1]]
            content = base64.b64encode(text.encode()).decode()
            answer = {"encoding": "base64", "content": content}
        elif "/jobs?" in path:
            jobs = self.jobs[int(path.split("/runs/")[1].split("/")[0])]
            answer = {"total_count": len(jobs), "jobs": jobs}
        elif path == "/rate_limit":
            core = {"remaining": self.requests_left_now}
            answer = {"resources": {"core": core}}
        else:
            return self._answer(path, super().request(method, path, body))
        self.sent.append((method, path))
        return answer

    def _answer(self, path: str, answer: Any) -> Any:
        if "/compare/" in path:
            answer["merge_base_commit"]["sha"] = self.merge_base
        return answer

    def _tree(self, commit: str) -> dict[str, Any]:
        files = self.old if commit == self.merge_base else self.new
        tree = [
            {"path": path, "mode": "100644", "type": "blob", "sha": blob(text)}
            for path, text in files.items()
        ]
        return {"sha": commit, "truncated": False, "tree": tree}


class Fake(ReadOnlyGitHub, MergeFake):
    """The real read-only client, in front of the fake."""


@pytest.fixture
def github() -> Fake:
    return Fake()


def waits(github: Fake, rules: MergeRules = RULES) -> str:
    return "; ".join(decide(github, POLICY, rules, 7, wait=0).waits)


def settings(**changes: Any) -> dict[str, Any]:
    return copy.deepcopy(DATA["merge"]) | changes


# Settings


@pytest.mark.parametrize(
    "broken",
    [
        None,
        settings(mode="on"),
        settings(mode="Report"),
        settings(tier_3="false"),
        settings(tier_3=None),
        settings(stories="yes"),
        settings(mode="auto"),
        settings(stories=0),
        settings(allowed=[]),
        settings(wait=[""]),
        settings(styling_only="docs/**"),
        settings(words={"money": ["tax"]}),
        settings(words={"money": ["tax"], "deleting": []}),
        settings(paused=False),
        {key: value for key, value in settings().items() if key != "wait"},
    ],
)
def test_a_missing_or_unknown_setting_lets_nothing_merge(
    broken: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    policy = Policy(DATA | {"merge": broken})
    with pytest.raises(SettingsError):
        policy.merge_rules()

    monkeypatch.setattr(Policy, "load", lambda: policy)
    monkeypatch.setattr(ReadOnlyGitHub, "from_environment", lambda: pytest.fail())
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert merge.main() == 1
    assert "nothing can merge" in capsys.readouterr().out


def test_a_setting_written_twice_stops_only_the_merge_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = POLICY_FILE.read_text("utf-8")
    twice = text.replace('"stories": true,', '"stories": true, "stories": true,')
    file = tmp_path / "policy.json"
    file.write_text(twice, encoding="utf-8")
    monkeypatch.setattr("factory.policy.POLICY_FILE", file)
    policy = Policy.load()
    assert policy.required_checks == POLICY.required_checks
    with pytest.raises(SettingsError, match="twice: stories"):
        policy.merge_rules()


def test_a_missing_repository_name_is_explained(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert merge.main() == 1
    assert "Set GITHUB_REPOSITORY" in capsys.readouterr().out


# Reading only


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PUT", f"/repos/{REPO}/pulls/7/merge", {}),
        ("POST", f"/repos/{REPO}/issues/7/comments", {"body": "Hi"}),
        ("PATCH", f"/repos/{REPO}/pulls/7", {}),
        ("DELETE", f"/repos/{REPO}/issues/7/labels/a", None),
        ("POST", "/graphql", {"query": "mutation{a}"}),
        ("POST", "/graphql", {"query": "query($a:ID!){a} mutation{b}"}),
        ("POST", "/graphql", {"query": " {a}"}),
    ],
)
def test_the_client_refuses_to_write(
    github: Fake, method: str, path: str, body: Any
) -> None:
    with pytest.raises(GitHubError, match="only reads"):
        github.request(method, path, body)
    assert github.sent == []


def test_a_whole_run_reports_without_the_app_or_any_write(
    github: Fake,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    for name in (
        "factory.app.sign_in",
        "factory.gate.sign_in",
        "factory.app.app_token",
    ):
        monkeypatch.setattr(name, lambda *_: pytest.fail("asked for the App's token"))
    monkeypatch.setattr(ReadOnlyGitHub, "from_environment", lambda: github)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    assert merge.main() == 0
    text = summary.read_text(encoding="utf-8")
    assert capsys.readouterr().out.strip() == text.strip()
    assert f"#7 ({HEAD}) would merge." in text
    assert "next one to merge would be #7" in text
    assert {method for method, path in github.sent if path != "/graphql"} == {"GET"}


@pytest.mark.parametrize(
    ("left", "result", "text"),
    [
        (500, 0, "would merge"),
        (499, 0, "no new report"),
        (None, 1, "how many requests are left"),
    ],
)
def test_it_leaves_requests_for_the_gate(
    github: Fake,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    left: Any,
    result: int,
    text: str,
) -> None:
    github.requests_left_now = left
    monkeypatch.setattr(ReadOnlyGitHub, "from_environment", lambda: github)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert merge.main() == result
    assert text in capsys.readouterr().out
    if left != 500:
        assert github.sent == [("GET", "/rate_limit")]


# The pull request


def test_low_risk_work_with_every_check_would_merge(github: Fake) -> None:
    decision = decide(github, POLICY, RULES, 7, wait=0)
    assert (decision.outcome, decision.waits) == (Outcome.OPEN, ())
    assert decision.merges


def change_pull(**changes: Any) -> Callable[[Fake], object]:
    return lambda github: github.pull.update(changes)


def change_run(**changes: Any) -> Callable[[Fake], object]:
    return lambda github: github.runs[0].update(changes)


def _older_pass(github: Fake) -> None:
    newer = ci_run(9, "pull_request", HEAD, "work") | {"conclusion": "failure"}
    github.runs.insert(0, newer)


def _same_commit(github: Fake) -> None:
    github.add_pull(8, [], state="closed")


def _other_pull(sha: str, branch: str, repo: str = REPO) -> Callable[[Fake], object]:
    head = {"sha": sha, "ref": branch, "repo": {"full_name": repo}}
    return lambda github: github.add_pull(8, [], state="closed", head=head)


def _new_base(name: str) -> Callable[[Fake], object]:
    def change(github: Fake) -> None:
        github.events[7] = [github.event(name, "2026-12-27T06:00:00Z")]

    return change


def _job(conclusion: str | None, *, twice: bool = False) -> Callable[[Fake], object]:
    def change(github: Fake) -> None:
        job = {"name": "Tests and Compose", "conclusion": conclusion}
        others = [item for item in github.jobs[1] if item["name"] != job["name"]]
        github.jobs[1] = [*others, *([job] if conclusion else []), *([job] * twice)]

    return change


def test_it_does_not_wait_for_a_branch_behind_main(github: Fake) -> None:
    github.merge_base = MERGE_BASE
    assert decide(github, POLICY, RULES, 7, wait=0).merges


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (change_pull(draft=True), "draft"),
        (change_pull(base={"ref": "other", "repo": {"full_name": REPO}}), "gate"),
        (_same_commit, "same commit"),
        (_other_pull(HEAD, "x&y"), "same commit"),
        (_other_pull("d" * 40, "work"), "same branch"),
        (_new_base("base_ref_changed"), "was changed"),
        (_new_base("automatic_base_change_succeeded"), "was changed"),
        (lambda github: github.runs.pop(0), "CI hasn't run"),
        (change_run(status="in_progress", conclusion=None), "CI hasn't finished"),
        (change_run(conclusion="failure"), "CI didn't pass"),
        (change_run(path=".github/workflows/other.yml"), "CI hasn't run"),
        (change_run(event="push"), "CI hasn't run"),
        (change_run(head_branch="other"), "CI hasn't run"),
        (_older_pass, "CI didn't pass"),
        (_job("skipped"), "Tests and Compose"),
        (_job(None), "Tests and Compose"),
        (_job("success", twice=True), "Tests and Compose"),
    ],
)
def test_it_waits_for_its_own_checks(
    github: Fake, change: Callable[[Fake], object], reason: str
) -> None:
    change(github)
    assert reason in waits(github)


def test_other_repositories_can_use_the_same_branch_name(github: Fake) -> None:
    _other_pull("d" * 40, "work", "someone/wellspent")(github)
    assert waits(github) == ""


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (UX.replace("[ ] Navigation", "[x] Navigation"), "a person checks"),
        (UX.replace("[x]", "[ ]"), "isn't answered"),
        (UX.replace("- [ ] Navigation\n", ""), "doesn't match"),
        (UX + UX, "needs one"),
        (f"<!--\n{UX}\n-->", "needs one"),
        (None, "needs one"),
    ],
)
def test_it_waits_for_the_ux_answer(github: Fake, body: Any, reason: str) -> None:
    github.pull["body"] = body
    assert reason in waits(github)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"body": QA.replace(HEAD, MAIN)}, "no QA report"),
        ({"body": QA.replace(HEAD, HEAD[:12])}, "no QA report"),
        ({"user": user("someone-else")}, "no QA report"),
        ({"updated_at": "2026-12-27T07:00:00Z"}, "was edited"),
        ({"node_id": "edited"}, "was edited"),
        ({"body": f"/qa-failed {HEAD}\nIt overflows."}, "didn't pass it"),
        ({"body": QA + "\n<!-- A note -->"}, "can't be read"),
        ({"body": QA.replace("nothing planned", "story #14")}, "Builds"),
        ({"body": QA.replace("Reviewer: passed", "Reviewer: failed")}, "Reviewer"),
        ({"body": QA.replace("not needed. Only", "not needed")}, "security"),
        ({"body": QA.replace(IMAGE, "None")}, "no screenshots"),
        ({"body": QA.replace("Small screens: passed. It", "It")}, "can't be read"),
        ({"body": QA.replace("passed. It fits", "failed. It fits")}, "everything"),
        (
            {
                "body": QA.replace("Small screens: passed.", "\n").replace(
                    " It fits at 360 pixels.\n", ""
                )
            },
            "everything",
        ),
    ],
)
def test_it_waits_for_a_complete_qa_report(
    github: Fake, changes: dict[str, Any], reason: str
) -> None:
    github.comments.clear()
    github.edited["edited"] = "2026-12-27T06:00:00Z"
    github.add_comment(7, **({"body": QA} | changes))
    assert reason in waits(github)


def test_the_newest_qa_report_counts(github: Fake) -> None:
    github.add_comment(7, f"/qa-failed {HEAD}\nIt overflows.")
    assert "QA didn't pass it" in waits(github)
    github.add_comment(7, QA)
    assert waits(github) == ""
    github.add_comment(7, "/qa-failed\nIt overflows.")
    assert "QA didn't pass it" in waits(github)


def test_a_still_for_a_person_line_waits_but_isnt_a_failure(github: Fake) -> None:
    github.comments.clear()
    person = "Sign in: still for a person. Nobody has signed in with the provider."
    github.add_comment(7, QA.replace("Reviewer:", f"{person}\nReviewer:"))
    reasons = waits(github)
    assert "leaves something for a person" in reasons
    assert "everything it checked passed" not in reasons
    github.comments.clear()
    only = QA.replace("Small screens: passed. It fits at 360 pixels.", person)
    github.add_comment(7, only)
    assert "everything it checked passed" in waits(github)


def test_a_qa_report_can_be_punctuated(github: Fake) -> None:
    github.comments.clear()
    report = QA.replace("Reviewer: passed", "Reviewer: passed.")
    github.add_comment(7, report.replace("Small screens", "Small screens (360 px)"))
    assert waits(github) == ""


def test_web_code_without_screens_can_say_nothing_visible_changed(
    github: Fake,
) -> None:
    path = f"{PLAN}dates.js"
    github.old = {path: "export const first = 1\n"}
    github.new = {path: "export const first = 2\n"}
    github.comments.clear()
    github.add_comment(7, QA.replace(IMAGE, "Nothing visible changed."))
    assert waits(github) == ""
    github.comments.clear()
    github.add_comment(7, QA.replace(IMAGE, "None"))
    assert "anything visible changed" in waits(github)


# Planned work


@pytest.mark.parametrize(
    ("place", "text"),
    [
        ("title", "Do part of #50"),
        ("body", UX + "\nSee https://github.com/lucus-labs/wellspent/issues/50."),
        ("commits", "Work on GH-50"),
    ],
)
def test_work_that_mentions_an_open_story_waits(
    github: Fake, place: str, text: str
) -> None:
    story = github.add_issue(50, title="[Story] Add a plan")
    if place == "commits":
        github.commits = [text]
    else:
        github.pull[place] = text
    assert "mentions story #50" in waits(github)
    story["state"] = "closed"
    assert waits(github) == ""


def test_mentioning_other_issues_is_fine_but_unreadable_ones_wait(github: Fake) -> None:
    github.pull["title"] = "Follow up on #51"
    assert "#51, which couldn't be read" in waits(github)
    github.add_issue(51, title="[Fix] The color")
    assert waits(github) == ""


@pytest.mark.parametrize(
    ("folders", "reason"),
    [
        ("- src/web/src/styles", "design #13 covers"),
        ("- src/api/app/features/plan", "design #13 covers"),
        ("- ../elsewhere", "can't be read"),
        ("- src/web/src/features/other", ""),
    ],
)
def test_work_that_an_open_design_covers_waits(
    github: Fake, folders: str, reason: str
) -> None:
    path = f"{PLAN}PlanView.vue"
    github.old[path], github.new[path] = "<p>One</p>\n", "<p>Two</p>\n"
    body = f"### Feature\n\n#12\n\n### Folders\n\n{folders}"
    github.add_issue(13, title="[Design] A design", body=body)
    assert reason in waits(github)
    assert bool(waits(github)) == bool(reason)


# Other kinds of pull request


def test_guarded_work_without_a_design_is_the_owners_to_merge(github: Fake) -> None:
    github.new["Makefile"] = "all:\n"
    decision = decide(github, POLICY, RULES, 7, wait=0)
    assert decision.outcome is Outcome.OWNER_DECIDES
    assert "the owner merges it" in str(decision)


def approved_factory_change(github: Fake) -> None:
    github.new = github.old | {"factory/gate.py": "pass\n"}
    github.pull["body"] = ""
    github.comments.clear()
    github.add_comment(7, f"/factory-approve {HEAD}")


def test_an_approved_factory_change_needs_only_its_switch(github: Fake) -> None:
    approved_factory_change(github)
    decision = decide(github, POLICY, RULES, 7, wait=0)
    assert (decision.outcome, decision.waits) == (Outcome.OWNER_COMMIT, ())
    assert not decision.merges
    assert "if `tier_3` were on" in str(decision)

    on = MergeRules(settings(tier_3=True))
    assert decide(github, POLICY, on, 7, wait=0).merges
    github.runs[0]["conclusion"] = "failure"
    assert "CI didn't pass" in waits(github, on)


@pytest.mark.parametrize("written", [True, False])
def test_a_factory_change_that_closes_any_issue_waits(
    github: Fake, written: bool
) -> None:
    approved_factory_change(github)
    github.add_issue(51)
    if written:
        github.pull["body"] = "Closes #51"
    else:
        github.closes[7] = [f"{REPO}#51"]
    assert "would close 1 issue" in waits(github)


AUTO = "factory:auto-merge"


def story_feature(github: Fake, *labels: str) -> None:
    """Make the pull request a story of design #13, for feature #12."""
    github.add_issue(12, "factory:feature-approved", *labels)
    github.add_issue(13, body="### Feature\n\n#12\n\n### Folders\n\ndocs\n")
    github.add_issue(14, locked=True)
    github.pull["body"] = f"Design: #13\nCloses #14\n\n{UX}"


def story_decision(
    github: Fake,
    monkeypatch: pytest.MonkeyPatch,
    *labels: str,
    rules: MergeRules = RULES,
) -> merge.Decision:
    # The gate has its own tests. Take its pass on a plain pull request first.
    report = merge.check(github, POLICY, 7, HEAD, 0)
    report.checked_as = Outcome.STORY
    monkeypatch.setattr(merge, "check", lambda *_: report)
    story_feature(github, *labels)
    github.add_comment(7, QA.replace("nothing planned", "story #14"))
    return decide(github, POLICY, rules, 7, wait=0)


def test_a_story_waits_for_its_switch(
    github: Fake, monkeypatch: pytest.MonkeyPatch
) -> None:
    off = MergeRules(settings(stories=False))
    decision = story_decision(github, monkeypatch, AUTO, rules=off)
    assert (decision.waits, decision.merges) == ((), False)
    assert "`stories`" in str(decision)


def test_a_story_of_a_feature_with_both_labels_would_merge(
    github: Fake, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert story_decision(github, monkeypatch, AUTO).merges


@pytest.mark.parametrize("who", ["lucusc", "lucus-labs", "LUCUS-LABS"])
def test_the_owner_or_the_organization_can_add_the_label(
    github: Fake, who: str
) -> None:
    story_feature(github)
    github.events[12].append(
        github.event("labeled", "2026-12-27T04:50:00Z", "factory:auto-merge", who)
    )
    github.issues[12]["labels"].append({"name": "factory:auto-merge"})
    assert merge.auto_merge_problem(github, POLICY, github.pull) is None


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda g: g.issues[12]["labels"].pop(), "doesn't have"),
        (
            lambda g: g.events[12][-1].update(actor=user("stranger")),
            "someone other than",
        ),
        (lambda g: g.edited.update({12: "2026-12-27T05:00:00Z"}), "edited after"),
        (lambda g: g.issues[12].update(user=user("stranger")), "wasn't filed"),
        (lambda g: g.issues[12].update(state="closed"), "is closed"),
        (lambda g: g.pull.update(body="Closes #14"), "doesn't name one design"),
    ],
)
def test_a_story_needs_the_owners_label_on_an_unedited_feature(
    github: Fake, change: Callable[[Fake], object], reason: str
) -> None:
    story_feature(github)
    github.events[12].append(
        github.event("labeled", "2026-12-27T04:50:00Z", "factory:auto-merge")
    )
    github.issues[12]["labels"].append({"name": "factory:auto-merge"})
    change(github)
    problem = merge.auto_merge_problem(github, POLICY, github.pull)
    assert problem
    assert reason in problem


def test_an_edit_before_the_label_doesnt_void_it(github: Fake) -> None:
    story_feature(github)
    github.events[12].append(
        github.event("labeled", "2026-12-27T04:50:00Z", "factory:auto-merge")
    )
    github.issues[12]["labels"].append({"name": "factory:auto-merge"})
    github.edited[12] = "2026-12-27T04:00:00Z"
    github.events[12][0]["created_at"] = "2026-12-27T04:30:00Z"
    assert merge.auto_merge_problem(github, POLICY, github.pull) is None


def test_a_feature_without_the_switch_makes_its_story_wait(
    github: Fake, monkeypatch: pytest.MonkeyPatch
) -> None:
    decision = story_decision(github, monkeypatch)
    assert not decision.merges
    assert "factory:auto-merge" in " ".join(decision.waits)


def test_the_feature_api_can_merge_by_itself() -> None:
    path = "src/api/app/features/plan/routes.py"
    assert file_reasons({path: "a = 1\n"}, {path: "a = 2\n"}) == []


# Everything at once


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (
            lambda github: github.add_issue(1, "factory:paused", state="closed"),
            "paused",
        ),
        (lambda github: github.runs[1].update(conclusion="failure"), "CI didn't pass"),
        (lambda github: github.runs.pop(1), "CI hasn't run"),
        (lambda github: github.jobs[2].pop(0), "exactly one pass"),
    ],
)
def test_everything_waits_while_paused_or_main_fails(
    github: Fake, change: Callable[[Fake], object], reason: str
) -> None:
    assert stop_reasons(github, POLICY) == []
    change(github)
    stops = stop_reasons(github, POLICY)
    assert reason in " ".join(stops)
    text = render(stops, decide_all(github, POLICY, RULES, wait=0))
    assert "Everything would wait, whatever each line below says:" in text
    assert "next one to merge" not in text


def test_one_unreadable_pull_request_doesnt_hide_the_others(
    github: Fake, monkeypatch: pytest.MonkeyPatch
) -> None:
    head = {"sha": "d" * 40, "ref": "other", "repo": {"full_name": REPO}}
    github.add_pull(6, [], head=head)
    github.failing = f"/repos/{REPO}/pulls/6"
    first, second = decide_all(github, POLICY, RULES, wait=0)
    assert "couldn't finish" in str(first)

    def unexpected(_: object, __: object, number: int, *rest: Any) -> Any:
        if number == 6:
            raise AttributeError("head")
        return check(github, POLICY, number, *rest)

    check = merge.check
    monkeypatch.setattr(merge, "check", unexpected)
    github.failing = ""
    first, second = decide_all(github, POLICY, RULES, wait=0)
    assert (first.number, first.merges) == (6, False)
    assert "couldn't finish" in str(first)
    assert (second.number, second.merges) == (7, True)


# Files


def file_reasons(
    old: dict[str, str],
    new: dict[str, str],
    mode: str = "100644",
    own: tuple[str, ...] = (),
) -> list[str]:
    texts = {blob(text): text for text in [*old.values(), *new.values()]}
    before = {path: ("100644", blob(text)) for path, text in old.items()}
    after = {path: (mode, blob(text)) for path, text in new.items()}
    changes = [
        Change(path, "added" if path not in old else "modified")
        if path in new
        else Change(path, "removed")
        for path in sorted(old.keys() | new.keys())
        if before.get(path) != after.get(path)
    ]
    check = FileCheck(POLICY, RULES, before, after, texts.__getitem__, own)
    return list(file_problems(check, changes))


def test_real_changes_that_could_have_merged() -> None:
    header = '<header class="flex{}">\n<a class="{}text-xl">wellspent</a>\n</header>\n'
    title = "it('shows the name', () => {\n})\n"
    # 39: a darker border, with its first test.
    assert not file_reasons({STYLE: OLD}, {STYLE: NEW, STYLE_TEST: title})
    # 40 and 64: documents.
    for path in ("docs/project-plan.md", "docs/development.md", "README.md"):
        assert not file_reasons({path: "- [ ] Done\n"}, {path: "- [x] Done\n"})
    # 43: spacing in the header, with a test added at the end.
    assert not file_reasons(
        {
            f"{SHELL}AppHeader.vue": header.format("", ""),
            f"{SHELL}AppHeader.test.js": title,
        },
        {
            f"{SHELL}AppHeader.vue": header.format(" gap-3", "shrink-0 "),
            f"{SHELL}AppHeader.test.js": f"{title}\nit('fits', () => {{\n}})\n",
        },
    )


@pytest.mark.parametrize(
    ("path", "old", "new", "expected"),
    [
        # 25: a title that shows the whole username.
        (
            f"{SHELL}AppHeader.vue",
            '<span class="truncate">{{ name }}</span>',
            '<span class="truncate" :title="name">{{ name }}</span>',
            ["shared, and more than its styling changed"],
        ),
        # 27: a link that skips to the content.
        (
            f"{SHELL}AppLayout.vue",
            "<main><slot /></main>",
            '<a href="#content">Skip</a>\n<main id="content"><slot /></main>',
            ["shared, and more than its styling changed"],
        ),
        # 29: the navigation's label.
        (
            f"{SHELL}AppNavigation.vue",
            '<nav class="flex" aria-label="Account sections">',
            '<nav class="flex flex-wrap" aria-label="Main">',
            ["always the owner's to merge"],
        ),
        # 37: a line about tax advice.
        (
            f"{SHELL}AppFooter.vue",
            '<footer class="flex">\n</footer>',
            '<footer class="flex">\n<p>Not tax or financial advice.</p>\n</footer>',
            [
                "shared, and more than its styling changed",
                "changing words about money (financial, tax)",
            ],
        ),
        # 42: dark colors, which replaced a rule and five test lines.
        (
            STYLE,
            "@custom-variant dark (&:is(.dark *));\n.dark { --ring: #000; }",
            "@media (prefers-color-scheme: dark) { :root { --ring: #9ff5df; } }",
            ["changing what a style refers to"],
        ),
        (
            STYLE_TEST,
            "expect(dark).toBe(1)\nexpect(light).toBe(2)\n",
            "expect(light).toBe(2)\nexpect(dark).toBe(1)\n",
            ["a test file with more than new tests at its end"],
        ),
    ],
)
def test_real_changes_that_waited(
    path: str, old: str, new: str, expected: list[str]
) -> None:
    assert file_reasons({path: old}, {path: new}) == expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("src/web/src/features/index.js", "always the owner's"),
        (f"{PLAN}index.js", "always the owner's"),
        (f"{PLAN}data.json", "not on the list"),
        ("src/web/src/components/ui/card/index.js", "not on the list"),
        ("src/web/src/components/ui/card/Card.VUE", "not on the list"),
        ("src/web/src/modules/auth/SignInView.vue", "Sign-in"),
        ("src/api/app/modules/plan/routes.py", "guarded"),
        ("brandnew/README.md", "not on the list"),
        ("src/engine/README.md", "Calculations"),
        ("deploy/README.md", "Deployment"),
        ("src/web/package.json", "Dependencies"),
        ("scripts/check.py", "Checks and scripts"),
        ("tests/reference/test_case.py", "Calculations"),
        ("tests/helper.py", "not on the list"),
        ("Makefile", "guarded"),
    ],
)
def test_other_places_wait(path: str, expected: str) -> None:
    [reason] = file_reasons({path: "1\n"}, {path: "2\n"})
    assert expected in reason


def test_a_feature_that_shows_saved_data_does_not_wait_for_that_reason() -> None:
    path = "src/web/src/features/household_profile/Profile.vue"
    assert file_reasons({path: "<p>1</p>\n"}, {path: "<p>2</p>\n"}) == []


def test_new_folders_deleted_files_and_unusual_modes_wait() -> None:
    path = f"{PLAN}PlanView.vue"
    page = {path: "<p>Hi</p>\n"}
    assert file_reasons({}, page) == ["in a new feature folder"]
    assert not file_reasons({f"{PLAN}index.js": ""}, page | {f"{PLAN}index.js": ""})
    assert file_reasons(page, {}) == ["deleted or moved"]
    assert file_reasons({"docs/a.md": "1"}, {"docs/a.md": "2"}, "120000") == [
        "not an ordinary file"
    ]


@pytest.mark.parametrize(
    ("old", "new", "waits"),
    [
        ('<p class="a">Hi</p>', '<p class="b">Hi</p>', False),
        ('<p class="a">Hi</p>', '<p class="[&>svg]:size-4">Hi</p>', False),
        ('<p class="a">Hi</p>', '<p :class="b">Hi</p>', True),
        ('<p :class="a">Hi</p>', '<p :class="b">Hi</p>', True),
        ('<p>class="a"</p>', '<p>class="b"</p>', True),
        (
            "<script setup>\nconst a = '<p class=\"a\">'\n</script>",
            "<script setup>\nconst a = '<p class=\"b\">'\n</script>",
            True,
        ),
        ('<p class="a">Hi</p>', '<p class="bg-[url(/a.png)]">Hi</p>', True),
        ('<p\n  class="a"\n>Hi</p>', '<p\n  class="b"\n>Hi</p>', False),
        ('<p v-if="a > 1" class="a">Hi</p>', '<p v-if="a > 1" class="b">Hi</p>', False),
        ("<p title=' class=\"a\"'>Hi</p>", "<p title=' class=\"b\"'>Hi</p>", True),
        ('<p @class="a">Hi</p>', '<p @class="b">Hi</p>', True),
        ('<p #class="a">Hi</p>', '<p #class="b">Hi</p>', True),
        ('<p .class="a">Hi</p>', '<p .class="b">Hi</p>', True),
        ("{{ '<p class=\"a\">' }}", "{{ '<p class=\"b\">' }}", True),
        ('<title><p class="a"></title>', '<title><p class="b"></title>', True),
        ('<!-- <p class="a"> -->', '<!-- <p class="b"> -->', True),
        ('<p class="a">Hi</p>', "<p class=\"content-['Hi']\">Hi</p>", True),
    ],
)
def test_shared_components_can_change_only_plain_classes(
    old: str, new: str, waits: bool
) -> None:
    path = "src/web/src/components/ui/card/Card.vue"
    assert bool(file_reasons({path: old}, {path: new})) == waits
    assert file_reasons({}, {path: new})


@pytest.mark.parametrize(
    ("added", "waits"),
    [
        ("@media (width > 40rem) { a { color: red; } }", False),
        ("a { @apply flex; }", False),
        ('@import "https://example.com/a.css";', True),
        ('@media print { } @IMPORT "a.css";', True),
        ('@media "\n; @import url(a.css);', True),
        ("@font-face { font-family: A; }", True),
        ("a { background: url(a.png); }", True),
        ('a { background: image-set(url(a.png) 1x, "b.png" 2x); }', True),
        ("a { composes: b from './c.css'; }", True),
        (r"a { background: u\72l(a.png); }", True),
        ("a { background: url(data:image/png;base64,AAAA); }", True),
    ],
)
def test_styles_cant_change_what_they_refer_to(added: str, waits: bool) -> None:
    assert bool(file_reasons({STYLE: OLD}, {STYLE: OLD + added})) == waits
    page = f"{PLAN}PlanView.vue"
    styled = {page: f"<style scoped>\n{OLD}{added}\n</style>"}
    assert bool(file_reasons({page: "<p />"}, styled)) == waits


def test_style_blocks_cant_load_another_file() -> None:
    page = f"{PLAN}PlanView.vue"
    assert file_reasons({page: "<p />"}, {page: '<p />\n<style src="./a.css"></style>'})


@pytest.mark.parametrize(
    "page",
    [
        '<p style="background: url(a.png)">Hi</p>',
        "<style>\na { color: red; } </styles>\n@import 'a.css';\n</style>",
        "<style lang='scss'>\na { color: red; }\n</style>",
    ],
)
def test_only_plain_styles_can_change_in_a_component(page: str) -> None:
    path = f"{PLAN}PlanView.vue"
    assert file_reasons({path: "<p />"}, {path: page}) == [
        "changing what a style refers to"
    ]


def test_changing_the_second_image_of_a_set_waits() -> None:
    before = 'a { background: image-set(url(a.png) 1x, "b.png" 2x); }'
    assert file_reasons({STYLE: before}, {STYLE: before.replace("b.png", "c.png")})


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("<p>Your savings</p>", ["money"]),
        ("const totalDebt = 1", ["money"]),
        ("const TFSARoom = 1", ["money"]),
        ("const net_income = 1", ["money"]),
        ("<p>Your RRSPs</p>", ["money"]),
        ("const totalTFSAs = 1", ["money"]),
        ("<p>It costs $5</p>", ["money"]),
        ("<button>Clear</button>", ["deleting"]),
        ("<p class=\"after:content-['Delete']\">Hi</p>", ["deleting"]),
        ("import { a } from './plan.test.js'", ["test file"]),
        ("const all = import.meta.glob('./*.js')", ["test file"]),
        ('<p v-html="text" />', ["HTML"]),
        ("fetch(address)", ["HTML"]),
        ("const plan = await getJson('api/plan')", ["HTML"]),
        ("await apiRequest('api/plan', options)", ["HTML"]),
        ("import { useAuth } from '@/modules/auth'", ["HTML"]),
        ("import a from './plan.test.js?v=1'", ["test file"]),
        ("<p>${{ total }}</p>", ["money"]),
        ("<p>{{ total }} $</p>", ["money"]),
        ("const shown = `$${total}`", ["money"]),
        ("const shown = `${total} €`", ["money"]),
        ("const shown = '$' + total", ["money"]),
        ("const shown = 'Now worth: $' + sum", ["money"]),
        ("const shown = total + ' €'", ["money"]),
        ('<p>{{ "CA$" + total }}</p>', ["money"]),
        ("<p>Your portfolio</p>", ["money"]),
        ("<p>This can't be undone</p>", ["deleting"]),
        ('<a href="https://example.com">Help</a>', ["HTML"]),
        ("<button>Removing</button>", ["deleting"]),
        ("<button @click='onDelete'>Go</button>", ["deleting"]),
        ("<input required>", ["required"]),
        ("<p>Welcome to Wellspent</p>", []),
        ("<p>Syntax for a rate-limited parent</p>", []),
        ('<p class="text-balance">Hi</p>', []),
        ("const size = `w-5${unit}`", []),
    ],
)
def test_words_about_money_deleting_and_required_fields_wait(
    line: str, expected: list[str]
) -> None:
    path = f"{PLAN}PlanView.vue"
    page = "<template>\n</template>\n"
    changed = page.replace("\n", f"\n{line}\n", 1)
    for reasons in (
        file_reasons({path: page}, {path: changed}),
        file_reasons({path: changed}, {path: page}),
    ):
        # Taking these away is fine.
        if expected in (["required"], ["test file"], ["HTML"]) and not reasons:
            continue
        assert len(reasons) == len(expected)
        assert all(
            word in reason for word, reason in zip(expected, reasons, strict=True)
        )
    assert bool(file_reasons({path: page}, {path: changed})) == bool(expected)


def test_the_code_that_a_reason_quotes_is_only_letters() -> None:
    path = f"{PLAN}PlanView.vue"
    [reason] = file_reasons(
        {path: "<p />"}, {path: "<a :href='`//a.example`' />\nimport\r('./a.js')"}
    )
    assert reason.endswith("(another site, import)")


@pytest.mark.parametrize(
    ("before", "after", "removed", "added", "passed"),
    [
        ("a b c", "a b c", "", "", ""),
        ("a b c", "a c d", "b", "d", ""),
        ("a b", "b a", "b", "b", "a"),
        ("a a b", "a b b", "a", "b", ""),
        ("x a y b z", "a b", "x y z", "", ""),
        ("a b", "c d e", "a b", "c d e", ""),
        # Only the lines between a moved line's old and new places count as passed.
        ("a b c x d", "a x b c d", "x", "x", "b c"),
        ("a x b c d", "a b c x d", "x", "x", "b c"),
        # When a line left two places, or came in at two, all of them count.
        ("x a b c d x", "a b x c d", "x x", "x", "a b c d"),
        ("a b x c d", "x a b c d x", "x", "x x", "a b c d"),
    ],
)
def test_the_fewest_lines_count_as_changed(
    before: str, after: str, removed: str, added: str, passed: str
) -> None:
    result = changed_lines(before.replace(" ", "\n"), after.replace(" ", "\n"))
    assert [sorted(lines) for lines in result] == [
        removed.split(),
        added.split(),
        passed.split(),
    ]


def test_moving_a_line_about_money_waits() -> None:
    path = f"{PLAN}PlanView.vue"
    lines = ["<p>Your income</p>", "<p>Your debt</p>"]
    [reason] = file_reasons({path: "\n".join(lines)}, {path: "\n".join(lines[::-1])})
    assert "money" in reason


@pytest.mark.parametrize("between", ["", "<hr>\n", "\n<br>\n<hr>\n"])
@pytest.mark.parametrize("money_first", [True, False])
def test_a_line_about_money_that_swaps_with_a_plain_one_waits(
    between: str, money_first: bool
) -> None:
    path = f"{PLAN}PlanView.vue"
    money, plain = "<p>Your debt</p>\n", "<p>Hello</p>\n"
    first, second = (money, plain) if money_first else (plain, money)
    old, new = first + between + second, second + between + first
    [reason] = file_reasons({path: old}, {path: new})
    assert "money (debt)" in reason
    # A line can also move past it without swapping, or change its spaces on the way.
    [reason] = file_reasons({path: old}, {path: f"{second}  {first}{between}"})
    assert "money (debt)" in reason


def test_a_plain_change_near_a_line_about_money_doesnt_wait() -> None:
    path = f"{PLAN}PlanView.vue"
    old = "<p>Hi</p>\n<hr>\n\n<p>Your debt</p>\n<p>Bye</p>\n<hr>\n"
    assert not file_reasons({path: old}, {path: old.replace("Hi", "Hello")})
    assert not file_reasons({path: old}, {path: old.replace("Bye", "Goodbye\n")})
    # An empty line that goes from one place and comes in another isn't a move.
    moved = f"\n{old.replace('\n\n', '\n')}"
    assert not file_reasons({path: moved}, {path: old})


def test_a_stylesheet_is_only_checked_for_words_it_can_show() -> None:
    rule = 'a::after {{ content: "{}"; text-wrap: balance; }}\n'
    assert not file_reasons({STYLE: OLD}, {STYLE: OLD + rule.format("Hi")})
    [reason] = file_reasons({STYLE: OLD}, {STYLE: OLD + rule.format("Delete")})
    assert "deleting" in reason


@pytest.mark.parametrize(
    ("new", "waits"),
    [
        ("import a from 'a'\nit('one', () => {\n})\n", False),
        ("it('one', () => {\n})\n\nit('two', () => {\n})\n", False),
        ("it('one', () => {\n  return\n})\n", True),
        ("return\nit('one', () => {\n})\n", True),
        ("import './setup.js'\nit('one', () => {\n})\n", True),
        ("it('one', () => {\n})\nit.only('two', () => {\n})\n", True),
        ("it('one', () => {\n})\nbeforeEach(() => {\n})\n", True),
        ("it('one', () => {\n})\nvi.mock('a')\n", True),
        ("it('one', () => {\n})\nvi.useFakeTimers()\n", True),
        ("it('one', () => {\n})\nmount(Page, { global: { mocks: {} } })\n", True),
        ("it('one', () => {\n})\nmount(Page, { global: { stubs: ['a'] } })\n", True),
        ("it('one', () => {\n})\nit('two', { skip: true }, () => {\n})\n", True),
        ("it('one', () => {\n})\nit['only']('two', () => {\n})\n", True),
        ("it('one', () => {\n})\nit('keeps only the page', () => {\n})\n", False),
        ("it('one', () => {\n})\nit('puts the skip link first', a)\n", False),
        ("it('one', () => {\n})\nit('says what it fails to do', a)\n", False),
        ("it('one', () => {\n})\n@pytest.mark.skipif(True)\n", True),
        ("it('one', () => {\n})\npytest.importorskip('a')\n", True),
        ("it('one', () => {\n})\n@pytest.fixture\n", True),
        ("it('one', () => {\n})\ndef setup_module():\n", True),
        ("it('one', () => {\n})\n@unittest.expectedFailure\n", True),
        ("it('one', () => {\n})\nvi.spyOn(a, 'b')\n", True),
        ("it('one', () => {\n})\nvi.stubGlobal('a', b)\n", True),
        ("it('one', () => {\n})\nvi.stubEnv('A', 'b')\n", True),
        ("it('one', () => {\n})\nconst a = vi.fn()\n", True),
        ("it('one', () => {\n})\naroundEach(a)\n", True),
        ("it('one', () => {\n})\nxit('two', a)\n", True),
        ("it('one', () => {\n})\ndef test_two(monkeypatch):\n", True),
        ("it('one', () => {\n})\n@patch('a.b')\n", True),
        ("it('one', () => {\n})\n@patch.object(a, 'b')\n", True),
        ("it('one', () => {\n})\na = MagicMock()\n", True),
        ("it('one', () => {\n})\na = client.patch('/b')\n", False),
        ("it('one', () => {\n})\nit('fits the exit', a)\n", False),
    ],
)
def test_an_existing_test_file_can_only_gain_tests(new: str, waits: bool) -> None:
    old = "it('one', () => {\n})\n"
    assert bool(file_reasons({STYLE_TEST: old}, {STYLE_TEST: new})) == waits


def test_a_new_test_file_can_share_setup() -> None:
    assert not file_reasons({}, {STYLE_TEST: "beforeEach(() => {\n})\nvi.mock('a')\n"})


def test_large_files_are_compared_quickly() -> None:
    started = time.monotonic()
    old = "\n".join(f"same\n{i}" for i in range(1_000))
    new = "\n".join(f"same\n{-i}" for i in range(1_000))
    changed_lines(old, new)
    ux_problem(f"## UX review\n- [ ] a{' ' * 60_000}b\n")
    assert time.monotonic() - started < 5


@pytest.mark.parametrize("text", ["a" * 100_001, "\n" * 2_001])
def test_very_large_files_wait(text: str) -> None:
    path = f"{PLAN}dates.js"
    assert file_reasons({path: "a"}, {path: text}) == ["too large to compare"]


def test_a_file_that_isnt_text_waits() -> None:
    def read(_: str) -> str:
        return b"\xff".decode("utf-8")

    files = {STYLE: ("100644", "1")}
    check = FileCheck(POLICY, RULES, files, files, read)
    assert check.reasons(Change(STYLE, "modified")) == ["not plain text"]


def test_the_whole_file_must_arrive(monkeypatch: pytest.MonkeyPatch) -> None:
    client = ReadOnlyGitHub("test-token", REPO, "https://api.invalid")
    answer = {"encoding": "none", "content": ""}
    monkeypatch.setattr(GitHub, "request", lambda *_: answer)
    with pytest.raises(GitHubError, match="all of file"):
        client.text_of("1")


# A story's own feature folders, in the shape of #163 (spending).
SPENDING_API = "src/api/app/features/spending/routes.py"
SPENDING_TEST = "src/api/app/features/spending/tests/test_routes.py"
SPENDING_WEB = "src/web/src/features/spending/Spending.vue"
OWN = ("src/api/app/features/spending", "src/web/src/features/spending")


def test_words_about_money_and_deleting_wait_outside_a_story() -> None:
    old = {SPENDING_API: "def total():\n    return 0\n"}
    new = {SPENDING_API: "def total(amount):\n    return delete(amount)\n"}
    reasons = " ".join(file_reasons(old, new))
    assert "money" in reasons and "deleting" in reasons


def test_a_story_may_change_words_about_money_in_its_own_feature() -> None:
    old = {SPENDING_API: "def total():\n    return 0\n"}
    new = {SPENDING_API: "def total(amount):\n    return delete(amount)\n"}
    assert file_reasons(old, new, own=OWN) == []


def test_a_story_may_edit_its_own_features_existing_tests() -> None:
    old = {
        SPENDING_TEST: "def test_a():\n    assert 1\n\n\ndef test_b():\n    assert 2\n"
    }
    new = {
        SPENDING_TEST: "def test_a():\n    assert 1 == 1\n\n\ndef test_b():\n    assert 2\n"
    }
    assert file_reasons(old, new)
    assert file_reasons(old, new, own=OWN) == []


def test_own_tests_still_can_not_skip_or_share_setup() -> None:
    old = {SPENDING_TEST: "def test_a():\n    assert 1\n"}
    new = {SPENDING_TEST: "@pytest.mark.skip\ndef test_a():\n    assert 1\n"}
    assert file_reasons(old, new, own=OWN) == [
        "new tests that skip, mock or share setup"
    ]


def test_shared_files_and_other_features_keep_every_rule() -> None:
    for path in ("src/web/src/components/ui/Row.vue", "src/api/app/features/pay/r.py"):
        old, new = {path: "a = 1\n"}, {path: "money = 2\n"}
        assert file_reasons(old, new, own=OWN)


def test_only_a_locked_story_folders_inside_features_are_its_own(github: Fake) -> None:
    story_feature(github, AUTO)
    github.issues[13]["body"] += (
        "\nIt adds src/web/src/features/spending/ and its API.\n"
    )
    github.issues[14]["body"] = (
        "### Folders\n\nsrc/api/app/features/spending\n"
        "src/web/src/features/spending/\nsrc/web/src/components\n"
        "src/api/app/features\nsrc/web/src/features/index.js\n"
        "src/api/app/features/__init__.py\n"
    )
    assert merge.own_feature_folders(github, POLICY, github.pull) == OWN
    github.issues[14]["locked"] = False
    assert merge.own_feature_folders(github, POLICY, github.pull) == ()


def test_a_story_can_not_claim_another_features_folder(github: Fake) -> None:
    story_feature(github, AUTO)
    github.issues[13]["body"] += "\nIt adds src/web/src/features/spending/.\n"
    github.issues[14]["body"] = (
        "### Folders\n\nsrc/web/src/features/spending\n"
        "src/web/src/features/pay/\nsrc/api/app/features/spendingx\n"
    )
    own = merge.own_feature_folders(github, POLICY, github.pull)
    assert own == ("src/web/src/features/spending",)
    path = "src/web/src/features/pay/Pay.vue"
    assert file_reasons({path: "a = 1\n"}, {path: "money = 2\n"}, own=own)


def test_a_lookalike_folder_does_not_own_another_feature() -> None:
    path = "src/web/src/features/spendingx/a.js"
    old, new = {path: "a = 1\n"}, {path: "money = 2\n"}
    assert file_reasons(old, new, own=OWN)


def test_a_story_directly_under_its_feature_would_merge(
    github: Fake, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = merge.check(github, POLICY, 7, HEAD, 0)
    report.checked_as = Outcome.STORY
    monkeypatch.setattr(merge, "check", lambda *_: report)
    github.add_issue(
        12,
        "factory:feature-approved",
        AUTO,
        title="[Feature] A feature",
        body="### Folders\n\ndocs\n",
    )
    github.add_issue(14, locked=True)
    github.pull["body"] = f"Design: #12\nCloses #14\n\n{UX}"
    github.add_comment(7, QA.replace("nothing planned", "story #14"))
    assert merge.auto_merge_problem(github, POLICY, github.pull) is None
    assert decide(github, POLICY, RULES, 7, wait=0).merges


def test_a_story_directly_under_a_feature_without_the_switch_waits(
    github: Fake,
) -> None:
    github.add_issue(
        12, "factory:feature-approved", title="[Feature] A feature", body=""
    )
    github.pull["body"] = "Design: #12\nCloses #14\n"
    problem = merge.auto_merge_problem(github, POLICY, github.pull)
    assert problem and "factory:auto-merge" in problem
