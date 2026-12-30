import pytest

from factory.github import GitHubError
from factory.policy import Policy
from factory.recheck import affected_pull_requests, rerun_gate
from factory.tests.fakes import HEAD, REPO, FakeGitHub, changed


def test_an_approval_affects_every_pull_request_with_a_design() -> None:
    github = FakeGitHub()
    github.add_pull(30, [changed("deploy/a")], body="Design: #12")
    github.add_pull(31, [changed("deploy/b")], body="Design: #13")
    github.add_pull(32, [changed("docs/c.md")], body="Plan: #12")
    fork = {"sha": HEAD, "ref": "x", "repo": {"full_name": "stranger/wellspent"}}
    github.add_pull(33, [changed("deploy/d")], body="Design: #12", head=fork)
    event = {"action": "edited", "issue": {"number": 12}}
    assert [p["number"] for p in affected_pull_requests(github, event)] == [30, 31]


def test_an_approval_comment_affects_only_its_own_pull_request() -> None:
    github = FakeGitHub()
    github.add_pull(30, [changed("factory/gate.py")])
    github.add_pull(31, [changed("deploy/b")], body="Design: #13")
    event = {"action": "created", "issue": {"number": 30}, "comment": {"body": "x"}}
    assert [p["number"] for p in affected_pull_requests(github, event)] == [30]

    github.pulls[30]["base"] = {"ref": "decoy", "repo": {"full_name": REPO}}
    assert affected_pull_requests(github, event) == []


def test_the_newest_run_is_repeated() -> None:
    github = FakeGitHub()
    github.runs = [
        {"id": 7, "head_sha": HEAD, "status": "completed"},
        {"id": 9, "head_sha": HEAD, "status": "completed"},
        {"id": 11, "head_sha": "c" * 40, "status": "completed"},
    ]
    rerun_gate(github, HEAD, wait=0)
    assert github.sent[-1] == ("POST", f"/repos/{REPO}/actions/runs/9/rerun")


def test_a_running_check_is_waited_for() -> None:
    github = FakeGitHub()
    github.runs = [
        {"id": 7, "head_sha": HEAD, "status": "completed"},
        {"id": 9, "head_sha": HEAD, "status": "in_progress"},
    ]
    with pytest.raises(GitHubError):
        rerun_gate(github, HEAD, tries=2, wait=0)
    assert all(method == "GET" for method, _ in github.sent)


def test_a_commit_that_was_never_checked_is_reported() -> None:
    with pytest.raises(GitHubError):
        rerun_gate(FakeGitHub(), HEAD, wait=0)


def test_a_stop_or_resume_rechecks_every_open_pull_request() -> None:
    policy = Policy.load()
    github = FakeGitHub()
    github.add_pull(30, [])
    github.add_pull(31, [])
    for event in (
        {"label": {"name": policy.labels["stop"]}},
        {"label": {"name": policy.labels["paused"]}},
        {"comment": {"body": "/factory-stop why"}, "issue": {"number": 5}},
        {"comment": {"body": "ok"}, "changes": {"body": {"from": "/factory-resume"}}},
    ):
        found = affected_pull_requests(github, event, policy)
        assert [p["number"] for p in found] == [30, 31]
