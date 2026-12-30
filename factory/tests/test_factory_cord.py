"""Check the andon cord: who can pull it, what it stops and what stops by itself."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from factory import cord
from factory.policy import Policy
from factory.tests.fakes import REPO, FakeGitHub

POLICY = Policy.load()
STOP = POLICY.labels["stop"]
PAUSED = POLICY.labels["paused"]
T1, T2, T3 = (f"2026-12-27T0{n}:00:00Z" for n in (1, 2, 3))


def labeled(github: FakeGitHub, number: int, label: str, at: str, actor: str) -> None:
    github.events.setdefault(number, []).append(
        github.event("labeled", at, label, actor)
    )


def test_only_the_owners_label_stops_an_item() -> None:
    github = FakeGitHub()
    github.add_issue(5)
    labeled(github, 5, STOP, T1, "stranger")
    assert cord.item_stop(github, POLICY, 5) is None
    labeled(github, 5, STOP, T2, "lucusc")
    assert "label" in (cord.item_stop(github, POLICY, 5) or "")
    github.events[5].append(github.event("unlabeled", T3, STOP, "stranger"))
    assert cord.item_stop(github, POLICY, 5)
    github.events[5].append(github.event("unlabeled", T3, STOP, "lucusc"))
    assert cord.item_stop(github, POLICY, 5) is None


def test_only_the_owners_first_line_stops_and_a_newer_resume_restarts() -> None:
    github = FakeGitHub()
    github.add_issue(5)
    github.add_comment(5, "/factory-stop why", user={"login": "stranger"})
    github.add_comment(5, "I wrote\n/factory-stop why")
    assert cord.item_stop(github, POLICY, 5) is None
    github.add_comment(5, "/factory-stop wrong scope", created_at=T1)
    assert "wrong scope" in (cord.item_stop(github, POLICY, 5) or "")
    github.add_comment(5, "/factory-resume", created_at=T2)
    assert cord.item_stop(github, POLICY, 5) is None
    github.add_comment(5, "/factory-stop again", created_at=T3)
    assert cord.item_stop(github, POLICY, 5)


def test_a_label_is_stopped_until_it_is_removed_or_resumed() -> None:
    github = FakeGitHub()
    github.add_issue(5, STOP)
    labeled(github, 5, STOP, T1, "lucusc")
    github.add_comment(5, "/factory-resume", created_at=T2)
    assert cord.item_stop(github, POLICY, 5) is None


def test_the_line_stops_only_for_the_pause_label_or_stop_all_on_the_pause_issue() -> (
    None
):
    github = FakeGitHub()
    github.add_issue(1)
    github.add_issue(2)
    assert cord.line_stop(github, POLICY) is None
    github.add_comment(2, "/factory-stop all")
    github.add_comment(1, "/factory-stop one story")
    assert cord.line_stop(github, POLICY) is None
    github.add_comment(1, "/factory-stop all", created_at=T1)
    assert "paused" in (cord.line_stop(github, POLICY) or "")
    github.add_comment(1, "/factory-resume", created_at=T2)
    assert cord.line_stop(github, POLICY) is None


def test_a_paused_label_from_a_stranger_does_not_pause() -> None:
    github = FakeGitHub()
    github.add_issue(9, PAUSED)
    github.events[9] = []
    labeled(github, 9, PAUSED, T1, "stranger")
    assert cord.line_stop(github, POLICY) is None
    labeled(github, 9, PAUSED, T2, "lucusc")
    assert cord.line_stop(github, POLICY)


def test_a_stop_reaches_everything_under_the_item() -> None:
    github = FakeGitHub()
    github.sub_issues[10] = [github.add_issue(11)]
    github.sub_issues[11] = [github.add_issue(12)]
    github.add_issue(10)
    github.add_comment(10, "/factory-stop hold", created_at=T1)
    assert cord.stop_with_parents(github, POLICY, github.issues[12])
    assert cord.stop_with_parents(github, POLICY, github.issues[11])
    github.add_comment(10, "/factory-resume", created_at=T2)
    assert cord.stop_with_parents(github, POLICY, github.issues[12]) is None


def run(github: FakeGitHub, number: int, sha: str, failed: list[str]) -> None:
    github.runs.append(
        {
            "id": number,
            "head_sha": sha,
            "status": "completed",
            "conclusion": "failure" if failed else "success",
            "head_repository": {"full_name": REPO},
        }
    )
    github.jobs[number] = [{"name": n, "conclusion": "failure"} for n in failed]


def commits(github: FakeGitHub, count: int, failed: list[str], gap: int = 0) -> None:
    github.pull_commits[7] = [
        {
            "sha": f"{n:040x}",
            "commit": {"committer": {"date": f"2026-12-27T0{n}:00:00Z"}},
        }
        for n in range(1, count + 1)
    ]
    for n in range(1, count + 1):
        run(github, n, f"{n:040x}", failed if n > gap else [])


def test_the_same_check_failing_after_two_fix_rounds_stops() -> None:
    github = FakeGitHub()
    pull = github.add_pull(7, [])
    commits(github, 2, ["Tests"])
    assert cord.check_failures(github, POLICY, pull) == []
    commits(github, 3, ["Tests"])
    [problem] = cord.check_failures(github, POLICY, pull)
    assert "Automatic stop" in problem
    assert "Tests" in problem


def test_a_check_that_passed_in_between_does_not_stop() -> None:
    github = FakeGitHub()
    pull = github.add_pull(7, [])
    commits(github, 3, ["Tests"], gap=0)
    run(github, 10, f"{2:040x}", [])
    github.runs = [r for r in github.runs if r["id"] != 2] + [github.runs[-1]]
    github.runs[-1]["head_sha"] = f"{2:040x}"
    assert cord.check_failures(github, POLICY, pull) == []


def test_a_resume_starts_the_count_again() -> None:
    github = FakeGitHub()
    pull = github.add_pull(7, [])
    commits(github, 3, ["Tests"])
    github.add_comment(7, "/factory-resume", created_at="2026-12-27T02:30:00Z")
    assert cord.check_failures(github, POLICY, pull) == []


def test_a_failing_reference_check_stops(monkeypatch: Any) -> None:
    github = FakeGitHub()
    pull = github.add_pull(7, [])
    commits(github, 1, ["Reference examples"])
    monkeypatch.setitem(POLICY.cord, "reference_checks", ["Reference examples"])
    [problem] = cord.check_failures(github, POLICY, pull)
    assert "reference examples" in problem


def test_a_design_story_cannot_change_factory_files() -> None:
    assert cord.tier_problem(POLICY, 3, True)
    assert not cord.tier_problem(POLICY, 3, False)
    assert not cord.tier_problem(POLICY, 2, True)


def commit_on_main(message: str, at: str) -> dict[str, Any]:
    return {"sha": "b" * 40, "commit": {"message": message, "committer": {"date": at}}}


def test_a_revert_on_main_stops_until_the_owner_resumes_on_the_pause_issue() -> None:
    github = FakeGitHub()
    github.add_issue(1)
    github.main_commits = [commit_on_main("Revert “Add pay”", T1)]
    assert "revert" in (cord.revert_stop(github, POLICY) or "")
    github.add_comment(1, "/factory-resume", created_at=T2)
    assert cord.revert_stop(github, POLICY) is None
    github.main_commits = [commit_on_main("Add a screen", T1)]
    github.comments.clear()
    assert cord.revert_stop(github, POLICY) is None


def test_a_stop_without_a_report_is_listed_after_ten_minutes() -> None:
    github = FakeGitHub()
    old = (datetime.now(UTC) - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    github.add_issue(5, STOP)
    labeled(github, 5, STOP, old, "lucusc")
    github.add_issue(1)
    [line] = cord.missing_reports(github, POLICY)
    assert "#5" in line
    github.add_comment(5, "## Stop report\nWhat was asked", created_at=old)
    assert cord.missing_reports(github, POLICY) == []


def test_a_pull_request_is_stopped_by_itself_without_a_parent_lookup() -> None:
    github = FakeGitHub()
    pull = github.add_pull(7, [])
    github.add_issue(7)
    assert cord.stopped_above(github, POLICY, pull, set(), None, None) == []
    labeled(github, 7, STOP, T2, "lucusc")
    github.issues[7]["labels"] = [{"name": STOP}]
    assert cord.stopped_above(github, POLICY, pull, set(), None, None)
    assert cord.stop_with_parents(
        github, POLICY, github.issues[7] | {"pull_request": {}}
    )
