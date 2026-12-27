import json
from pathlib import Path
from typing import Any

import pytest

from factory import gate
from factory.gate import Report, check, plan_numbers, render
from factory.github import GitHub
from factory.policy import NEVER, Policy
from factory.tests.fakes import (
    HEAD,
    MERGE_BASE,
    REPO,
    FakeApp,
    FakeGitHub,
    changed,
)

POLICY = Policy.load()
APPROVED = "factory:plan-approved"
AUTH = "src/api/app/modules/auth/auth.py"


def run(github: FakeGitHub, head: str = HEAD) -> Report:
    return check(github, POLICY, 30, head, wait=0)


def pull_with(*files: Any, **pull: Any) -> FakeGitHub:
    github = FakeGitHub()
    github.add_pull(30, list(files), **pull)
    return github


def tier_2(**plan: Any) -> FakeGitHub:
    """A Tier 2 pull request whose plan was approved at 04:49:45."""
    github = FakeGitHub()
    github.add_pull(30, [changed(AUTH)], body="Tighten sign-in.\r\n\r\nPlan: #12\r\n")
    github.add_issue(12, APPROVED, **plan)
    return github


def tier_3(*files: Any) -> FakeGitHub:
    github = FakeGitHub()
    github.add_pull(30, [changed("factory/gate.py"), *files])
    return github


@pytest.mark.parametrize("path", ["docs/plan.md", "src/web/src/features/index.js"])
def test_open_and_standard_work_needs_no_issue(path: str) -> None:
    assert run(pull_with(changed(path))).passed


def test_highest_tier_decides() -> None:
    report = run(pull_with(changed("docs/plan.md"), changed(AUTH)))
    assert report.tier == 2
    assert not report.passed


def test_secrets_are_rejected_even_with_an_approved_plan() -> None:
    github = tier_2()
    github.add_pull(30, [changed(".env", "added")], body="Plan: #12")
    report = run(github)
    assert report.tier == NEVER
    assert not report.passed


# Tier 2


def test_approved_plan_passes() -> None:
    assert run(tier_2()).passed


def test_one_plan_covers_several_pull_requests() -> None:
    github = tier_2()
    github.add_pull(31, [changed("deploy/README.md")], body="Plan: #12")
    assert run(github).passed
    assert check(github, POLICY, 31, HEAD, wait=0).passed


@pytest.mark.parametrize(
    ("edited", "passes"),
    [
        ("2026-12-27T04:00:00Z", True),
        ("2026-12-27T04:49:45Z", False),
        ("2026-12-27T05:53:13Z", False),
    ],
)
def test_editing_a_plan_after_approval_voids_it(edited: str, passes: bool) -> None:
    github = tier_2()
    github.edited[12] = edited
    assert run(github).passed is passes


def test_reapplying_the_label_restores_approval() -> None:
    github = tier_2()
    github.edited[12] = "2026-12-27T05:53:13Z"
    github.events[12] += [
        github.event("renamed", "2026-12-27T05:53:13Z"),
        github.event("unlabeled", "2026-12-27T06:00:00Z", APPROVED),
    ]
    assert not run(github).passed
    github.events[12].append(github.event("labeled", "2026-12-27T06:00:01Z", APPROVED))
    assert run(github).passed


def test_changing_the_title_after_approval_voids_it() -> None:
    github = tier_2()
    github.events[12].append(github.event("renamed", "2026-12-27T04:49:45Z"))
    assert not run(github).passed


def test_reopening_a_finished_plan_does_not_restore_its_approval() -> None:
    github = tier_2()
    github.events[12] += [
        github.event("closed", "2026-12-27T06:00:00Z"),
        github.event("reopened", "2026-12-27T07:00:00Z", actor="Copilot"),
    ]
    assert not run(github).passed
    github.events[12].append(github.event("labeled", "2026-12-27T08:00:00Z", APPROVED))
    assert run(github).passed


def test_only_the_owner_can_approve_a_plan() -> None:
    github = tier_2()
    github.events[12].append(
        github.event("labeled", "2026-12-27T06:00:00Z", APPROVED, actor="Copilot")
    )
    assert not run(github).passed


def test_plan_must_be_an_open_labeled_issue() -> None:
    assert not run(tier_2(state="closed")).passed
    assert not run(tier_2(labels=[])).passed
    assert not run(tier_2(pull_request={"url": "https://api.invalid"})).passed


def test_only_one_plan_is_active_at_a_time() -> None:
    github = tier_2()
    github.add_issue(13, APPROVED)
    assert not run(github).passed
    github.issues[13]["state"] = "closed"
    assert run(github).passed


def test_guarded_files_outside_the_plans_folders_are_pointed_out() -> None:
    folders = "### Folders\n\nsrc/api/app/modules/auth\n"
    github = tier_2(body=folders)
    assert "aren't in a folder" not in render(run(github))
    github.add_pull(30, [changed(AUTH), changed("deploy/x.yml")], body="Plan: #12")
    report = run(github)
    assert report.passed
    assert "`deploy/x.yml`" in render(report)

    moved = changed(AUTH, "renamed", "src/engine/projection.py")
    github.add_pull(30, [moved], body="Plan: #12")
    assert "`src/engine/projection.py`" in render(run(github))


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (None, set()),
        ("Plan: #12", {12}),
        ("text\r\nplan: #12\r\nPlan: #12\r\n", {12}),
        ("Plan: #12\nPlan: #13", {12, 13}),
        ("See Plan: #12", set()),
        ("Plan: other/repo#12", set()),
        ("Closes #12", set()),
        ("<!-- example:\nPlan: #12\n-->\nPlan: #13", {13}),
        ("<!--\nPlan: #12", set()),
    ],
)
def test_reading_the_plan_link(body: str | None, expected: set[int]) -> None:
    assert plan_numbers(body) == expected


def test_a_pull_request_links_exactly_one_plan() -> None:
    github = tier_2()
    github.pulls[30]["body"] = "Plan: #12\nPlan: #13"
    assert not run(github).passed


# Tier 3


def test_owner_approves_the_exact_commit() -> None:
    github = tier_3()
    report = run(github)
    assert not report.passed
    assert f"`/factory-approve {HEAD}`" in render(report)
    github.add_comment(30, f"/factory-approve {HEAD}\r\n")
    assert run(github).passed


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
    ["/git/ref/", "/compare/", "/git/trees/", "/events", "/graphql", "labels="],
)
def test_api_errors_fail_the_check(
    failing: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = tier_2()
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


def test_file_names_cannot_inject_commands_or_markdown() -> None:
    name = "x/a\n::error::`[click](https://bad.invalid)` <b>é</b>"
    text = render(run(pull_with(changed(name))))
    assert "\n::" not in text
    assert "https:" not in text
    assert "<b>" not in text
