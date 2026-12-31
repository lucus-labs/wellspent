"""Queueing: only in `merge` mode, only after a fresh look, only at the judged commit."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from factory import enqueue
from factory.enqueue import ENQUEUE, run
from factory.gate import Outcome
from factory.github import GitHub, GitHubError
from factory.merge import ReadOnlyGitHub, decide
from factory.policy import MergeRules
from factory.tests import test_factory_merge as base
from factory.tests.fakes import HEAD, REPO
from factory.tests.test_factory_merge import POLICY, RULES, Fake, settings

MERGE = MergeRules(settings(mode="merge"))


@pytest.fixture
def github() -> Fake:
    return base.github.__wrapped__()  # type: ignore[attr-defined]


class FakeMerger(GitHub):
    """The merger App's client. It records what it's asked to do."""

    def __init__(self) -> None:
        super().__init__("merger-token", REPO, "https://api.invalid")
        self.sent: list[tuple[str, str, Any]] = []

    def request(self, method: str, path: str, body: Any = None) -> Any:
        self.sent.append((method, path, body))
        return {"data": {"enqueuePullRequest": {"mergeQueueEntry": {"id": "q"}}}}


def queued(github: Fake, rules: MergeRules = MERGE) -> tuple[str, FakeMerger]:
    merger = FakeMerger()
    github.pull["node_id"] = "PR_node"
    return run(github, POLICY, rules, lambda: merger), merger


def test_it_queues_the_judged_commit_and_nothing_else(github: Fake) -> None:
    text, merger = queued(github)
    assert "was put in the merge queue" in text
    queue = [item for item in merger.sent if item[1] == "/graphql"]
    assert len(queue) == 1
    query = queue[0][2]["query"]
    assert query == ENQUEUE
    assert "enqueuePullRequest" in query
    assert "expectedHeadOid: $head" in query
    assert "enablePullRequestAutoMerge" not in query
    assert queue[0][2]["variables"] == {"pull": "PR_node", "head": HEAD}
    assert {method for method, *_ in merger.sent} <= {"POST", "DELETE"}
    assert "merge" not in {path.rsplit("/", 1)[-1] for _, path, _ in merger.sent}


def test_report_mode_never_asks_for_the_key(github: Fake) -> None:
    def refuse() -> GitHub:
        pytest.fail("asked for the merger App's key")

    assert "nothing was queued" in run(github, POLICY, RULES, refuse)
    assert github.sent == []


def test_main_in_report_mode_never_reads_the_key(
    github: Fake, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        enqueue, "merger_sign_in", lambda *_: pytest.fail("asked for the key")
    )
    monkeypatch.setattr(ReadOnlyGitHub, "from_environment", lambda: github)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setenv("FACTORY_MERGE_APP_PRIVATE_KEY", "secret")
    assert enqueue.main([]) == 0
    assert "`report`" in capsys.readouterr().out
    assert enqueue.main(["mode"]) == 0
    assert capsys.readouterr().out == "mode=report\n"


def stop_line(github: Fake) -> None:
    github.add_issue(1, "factory:paused")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (stop_line, "paused"),
        (lambda g: g.runs[1].update(conclusion="failure"), "didn't pass"),
        (lambda g: g.pull.update(draft=True), "draft"),
    ],
)
def test_it_looks_again_right_before_queueing(
    github: Fake, change: Callable[[Fake], object], reason: str
) -> None:
    github.pull["node_id"] = "PR_node"
    judged = decide(github, POLICY, MERGE, 7, wait=0)
    assert judged.merges
    change(github)
    merger = FakeMerger()
    text = enqueue.enqueue(github, POLICY, MERGE, judged, lambda: merger)
    assert "would wait" in text and reason in text
    assert merger.sent == []


def test_a_stop_comment_on_the_pull_request_stops_it(github: Fake) -> None:
    github.pull["node_id"] = "PR_node"
    judged = decide(github, POLICY, MERGE, 7, wait=0)
    github.add_comment(7, "/factory-stop why")
    merger = FakeMerger()
    text = enqueue.enqueue(github, POLICY, MERGE, judged, lambda: merger)
    assert "would wait" in text
    assert merger.sent == []


def test_a_head_that_moved_is_not_queued(github: Fake) -> None:
    github.pull["node_id"] = "PR_node"
    judged = decide(github, POLICY, MERGE, 7, wait=0)
    github.pull["head"] = github.pull["head"] | {"sha": "b" * 40}
    merger = FakeMerger()
    text = enqueue.enqueue(github, POLICY, MERGE, judged, lambda: merger)
    assert "would wait" in text and "head moved" in text
    assert merger.sent == []


def test_a_refusal_from_github_is_an_error(github: Fake) -> None:
    class Refusing(FakeMerger):
        def request(self, method: str, path: str, body: Any = None) -> Any:
            return {"errors": [{"message": "head changed"}]}

    github.pull["node_id"] = "PR_node"
    with pytest.raises(GitHubError, match="didn't queue"):
        run(github, POLICY, MERGE, lambda: Refusing())


def test_a_tier_3_pull_request_is_never_queued_by_itself(
    github: Fake, monkeypatch: pytest.MonkeyPatch
) -> None:
    github.pull["node_id"] = "PR_node"
    judged = decide(github, POLICY, MERGE, 7, wait=0)
    tier_3 = replace(judged, outcome=Outcome.OWNER_COMMIT)
    merger = FakeMerger()
    monkeypatch.setattr(enqueue, "decide", lambda *_: tier_3)
    text = enqueue.enqueue(github, POLICY, MERGE, judged, lambda: merger)
    assert "isn't work that can queue itself" in text
    monkeypatch.setattr(enqueue, "decide_all", lambda *_: [tier_3])
    assert "no pull request could merge" in run(github, POLICY, MERGE, lambda: merger)
    assert merger.sent == []


def test_a_pull_request_already_in_the_queue_is_skipped(
    github: Fake, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(enqueue, "in_queue", lambda *_: True)
    text, merger = queued(github)
    assert "no pull request could merge" in text
    assert merger.sent == []


def test_it_stops_when_few_requests_are_left(
    github: Fake, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ReadOnlyGitHub, "from_environment", lambda: github)
    monkeypatch.setattr(ReadOnlyGitHub, "requests_left", lambda self: 3, raising=False)
    monkeypatch.setattr(github, "requests_left", lambda: 3, raising=False)
    monkeypatch.setattr(
        enqueue, "merger_sign_in", lambda *_: pytest.fail("asked for the key")
    )
    monkeypatch.setattr(enqueue, "run", lambda *_: pytest.fail("went on"))
    monkeypatch.setattr(enqueue.Policy, "merge_rules", lambda self: MERGE)
    assert enqueue.main([]) == 0
