import base64
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

from factory import app, gate
from factory.github import GitHub, GitHubError
from factory.tests.fakes import HEAD, MAIN, REPO, FakeApp, FakeGitHub, changed

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
API = "https://api.invalid"
QUEUED = "d" * 40
AHEAD = "e" * 40
PLAN = "docs/plan.md"
OLD, NEW = "0" * 40, "1" * 40
QUEUE_BRANCH = f"gh-readonly-queue/main/pr-30-{MAIN}"


@pytest.fixture(scope="module")
def private_key() -> str:
    """A throwaway key made for this run. Never commit one."""
    return subprocess.run(
        ["openssl", "genrsa", "2048"], check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def app_settings(monkeypatch: pytest.MonkeyPatch, private_key: str) -> None:
    monkeypatch.setenv(app.ID_VARIABLE, "12345")
    monkeypatch.setenv(app.KEY_VARIABLE, private_key)


@pytest.fixture
def pull(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeGitHub:
    """A Tier 0 pull request, which passes, and the event that starts the gate."""
    github = FakeGitHub()
    github.add_pull(30, [changed(PLAN)])
    event = tmp_path / "event.json"
    event.write_text(
        json.dumps({"pull_request": {"number": 30, "head": {"sha": HEAD}}})
    )
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setenv("GITHUB_RUN_ID", "77")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(GitHub, "from_environment", lambda: github)
    return github


@pytest.fixture
def queue(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, pull: FakeGitHub
) -> dict[str, Any]:
    """The same pull request in the merge queue, and the event that CI's start sends."""
    pull.parents[QUEUED] = [MAIN, HEAD]
    pull.branches = {"work": HEAD, QUEUE_BRANCH: QUEUED}
    before = {"README.md": OLD, PLAN: OLD}
    pull.trees = {MAIN: before, QUEUED: before | {PLAN: NEW}}
    run = {"event": "merge_group", "head_sha": QUEUED, "head_branch": QUEUE_BRANCH}
    event = tmp_path / "queue.json"
    event.write_text(json.dumps({"workflow_run": run}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    return run


@pytest.fixture
def fake_app(monkeypatch: pytest.MonkeyPatch, pull: FakeGitHub) -> FakeApp:
    fake = FakeApp()
    monkeypatch.setattr(gate, "sign_in", lambda *_: fake)
    return fake


# Signing in


def test_app_token_is_signed_by_the_key(tmp_path: Path, private_key: str) -> None:
    message, signature = app.app_token("12345", private_key, 1000).rsplit(".", 1)
    header, claims = (json.loads(decode(part)) for part in message.split("."))
    assert header["alg"] == "RS256"
    assert claims == {"iat": 940, "exp": 1300, "iss": "12345"}

    (tmp_path / "key").write_text(private_key)
    (tmp_path / "signature").write_bytes(decode(signature))
    subprocess.run(
        [
            *("openssl", "dgst", "-sha256", "-prverify", str(tmp_path / "key")),
            *("-signature", str(tmp_path / "signature")),
        ],
        input=message.encode(),
        capture_output=True,
        check=True,
    )


def decode(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def test_app_only_asks_to_write_checks_here(
    monkeypatch: pytest.MonkeyPatch, app_settings: None
) -> None:
    sent: list[Any] = []

    def request(self: GitHub, method: str, path: str, body: Any = None) -> Any:
        sent.append((method, path, body))
        return {"id": 9} if method == "GET" else {"token": "app-token"}

    monkeypatch.setattr(GitHub, "request", request)
    app.sign_in(REPO, API)
    assert sent == [
        ("GET", f"/repos/{REPO}/installation", None),
        (
            "POST",
            "/app/installations/9/access_tokens",
            {"repositories": ["wellspent"], "permissions": {"checks": "write"}},
        ),
    ]


def test_merger_app_uses_its_own_key_and_only_asks_to_queue(
    monkeypatch: pytest.MonkeyPatch, private_key: str
) -> None:
    monkeypatch.setenv(app.MERGE_ID_VARIABLE, "777")
    monkeypatch.setenv(app.MERGE_KEY_VARIABLE, private_key)
    sent: list[Any] = []

    def request(self: GitHub, method: str, path: str, body: Any = None) -> Any:
        sent.append((method, path, body))
        return {"id": 9} if method == "GET" else {"token": "merge-token"}

    monkeypatch.setattr(GitHub, "request", request)
    app.merger_sign_in(REPO, API)
    assert sent[1][2]["permissions"] == {
        "contents": "write",
        "pull_requests": "write",
        "issues": "read",
    }
    assert app.MERGE_KEY_VARIABLE not in app.os.environ


def test_key_is_never_an_argument_or_left_in_the_environment(
    monkeypatch: pytest.MonkeyPatch, app_settings: None, private_key: str
) -> None:
    calls: list[Any] = []
    real_run = subprocess.run

    def run(*args: Any, **options: Any) -> Any:
        calls.append((args, options))
        return real_run(*args, **options)

    monkeypatch.setattr(app.subprocess, "run", run)
    monkeypatch.setattr(GitHub, "request", lambda *_: {"id": 9, "token": "app-token"})
    app.sign_in(REPO, API)
    assert len(calls) == 1
    assert calls[0][1]["env"] == {}
    assert calls[0][0][0][-1].startswith("/dev/fd/")
    assert private_key.splitlines()[1] not in repr(calls)
    assert app.KEY_VARIABLE not in app.os.environ


@pytest.mark.parametrize(
    ("name", "value", "reason"),
    [
        (app.KEY_VARIABLE, "", "is missing or invalid"),
        (app.KEY_VARIABLE, "not-a-key-but-still-private", "that openssl can use"),
        (app.KEY_VARIABLE, "x" * 100_000, "a private key."),
        (app.ID_VARIABLE, "", "is missing or invalid"),
        (app.ID_VARIABLE, "12345\n::error::", "is missing or invalid"),
    ],
)
def test_bad_app_settings_fail_the_job(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    app_settings: None,
    pull: FakeGitHub,
    name: str,
    value: str,
    reason: str,
) -> None:
    monkeypatch.setenv(name, value)
    assert gate.main() == 1
    output = capsys.readouterr()
    assert reason in output.out
    if value:
        assert value not in output.out + output.err


def test_errors_never_show_the_token() -> None:
    # Python refuses this header and quotes it in the error.
    client = GitHub("private\ntoken", REPO, API)
    with pytest.raises(GitHubError) as caught:
        client.request("GET", "/")
    assert "ValueError" in str(caught.value)
    assert "private" not in str(caught.value)


# Reporting


def test_result_blocks_until_the_check_is_done(
    monkeypatch: pytest.MonkeyPatch, fake_app: FakeApp
) -> None:
    real_check = gate.check

    def check(*args: Any) -> gate.Report:
        assert fake_app.checks[-1]["status"] == "in_progress"
        return real_check(*args)

    monkeypatch.setattr(gate, "check", check)
    assert gate.main() == 0
    result = fake_app.checks[-1]
    assert (result["name"], result["head_sha"]) == ("Factory result", HEAD)
    assert result["details_url"].endswith(f"/{REPO}/actions/runs/77")
    assert fake_app.counted == "success"
    assert fake_app.signed_out


def test_newest_result_counts(pull: FakeGitHub, fake_app: FakeApp) -> None:
    assert gate.main() == 0
    pull.add_pull(30, [changed("deploy/Dockerfile")], body="Design: #12")
    pull.add_issue(12)
    assert gate.main() == 1
    assert fake_app.counted == "failure"
    output = fake_app.checks[-1]["output"]
    assert output["title"] == "Not yet"
    assert "Design #12 needs exactly one" in output["summary"]
    pull.add_pull(30, [changed("docs/plan.md")])
    assert gate.main() == 0
    assert fake_app.counted == "success"


def test_the_result_says_when_the_owner_decides(
    pull: FakeGitHub, fake_app: FakeApp
) -> None:
    pull.add_pull(30, [changed("deploy/Dockerfile")])
    assert gate.main() == 0
    output = fake_app.checks[-1]["output"]
    assert "the owner decides by merging" in output["title"]
    assert "No approved feature covers this" in output["summary"]


def test_older_pass_stops_counting_if_the_check_crashes(
    monkeypatch: pytest.MonkeyPatch, fake_app: FakeApp
) -> None:
    assert gate.main() == 0

    def crash(*_: Any) -> gate.Report:
        raise KeyError("head")

    monkeypatch.setattr(gate, "check", crash)
    with pytest.raises(KeyError):
        gate.main()
    assert fake_app.counted is None
    assert fake_app.signed_out


def test_older_pass_stops_counting_if_github_fails(
    pull: FakeGitHub, fake_app: FakeApp
) -> None:
    assert gate.main() == 0
    pull.failing = "/compare/"
    assert gate.main() == 1
    assert fake_app.counted == "failure"


@pytest.mark.parametrize("failing", ["POST", "PATCH"])
def test_job_fails_if_the_app_cannot_report(fake_app: FakeApp, failing: str) -> None:
    fake_app.failing = failing
    assert gate.main() == 1
    assert not any(check["conclusion"] for check in fake_app.checks)


@pytest.mark.parametrize(
    "answer", [{"status": "in_progress"}, {"status": "completed"}, None]
)
def test_result_must_be_recorded_as_sent(
    monkeypatch: pytest.MonkeyPatch, answer: dict[str, Any] | None
) -> None:
    fake = FakeApp()
    result = app.Result(fake, HEAD, "")
    monkeypatch.setattr(fake, "request", lambda *_: answer and {"id": 0} | answer)
    with pytest.raises(GitHubError):
        result.finish(True, "Passed", "")


def test_failing_to_sign_out_keeps_the_result(fake_app: FakeApp) -> None:
    fake_app.failing = "DELETE"
    assert gate.main() == 0
    assert fake_app.counted == "success"


# The merge queue


@pytest.mark.usefixtures("queue")
def test_the_queue_gets_its_own_result(pull: FakeGitHub, fake_app: FakeApp) -> None:
    assert gate.main() == 0
    [check] = fake_app.checks
    assert (check["head_sha"], check["conclusion"]) == (QUEUED, "success")
    assert f"#30 at commit {HEAD}" in check["output"]["summary"]
    assert pull.compared == HEAD


@pytest.mark.usefixtures("queue")
def test_the_queue_judges_only_the_pull_requests_own_changes(
    pull: FakeGitHub, fake_app: FakeApp
) -> None:
    pull.add_pull(29, [changed("factory/gate.py")], head={"sha": AHEAD})
    pull.parents[QUEUED] = [AHEAD, HEAD]
    pull.trees[AHEAD] = pull.trees[MAIN] | {"factory/gate.py": NEW}
    pull.trees[QUEUED] = pull.trees[AHEAD] | {PLAN: NEW}
    assert gate.main() == 0
    assert fake_app.counted == "success"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        # Main moved the file, so Git makes the change in its new place.
        ({"factory/plan.md": OLD}, {"factory/plan.md": NEW}),
        ({PLAN: OLD}, {PLAN: NEW, "factory/plan.md": NEW}),
        ({PLAN: OLD, "factory/plan.md": OLD}, {PLAN: NEW}),
    ],
)
@pytest.mark.usefixtures("queue")
def test_the_queue_refuses_a_change_that_the_gate_did_not_check(
    pull: FakeGitHub,
    fake_app: FakeApp,
    before: dict[str, str],
    after: dict[str, str],
) -> None:
    pull.trees = {MAIN: before, QUEUED: after}
    assert gate.main() == 1
    [check] = fake_app.checks
    assert (check["head_sha"], fake_app.counted) == (QUEUED, "failure")
    assert "`factory/plan.md`" in check["output"]["summary"]


@pytest.mark.usefixtures("queue")
def test_the_queue_refuses_an_edit_that_was_checked_as_a_new_file(
    pull: FakeGitHub, fake_app: FakeApp
) -> None:
    test = "src/engine/tests/test_new.py"
    pull.files[30] = [changed(test, "added")]
    pull.trees = {MAIN: {}, QUEUED: {test: NEW}}
    assert gate.main() == 0

    pull.trees[MAIN] = {test: OLD}
    assert gate.main() == 1
    assert fake_app.counted == "failure"


@pytest.mark.usefixtures("queue")
def test_the_queue_reads_approvals_again(pull: FakeGitHub, fake_app: FakeApp) -> None:
    pull.files[30] = [changed("factory/gate.py")]
    pull.trees = {MAIN: {"factory/gate.py": OLD}, QUEUED: {"factory/gate.py": NEW}}
    assert gate.main() == 1
    assert (fake_app.checks[0]["head_sha"], fake_app.counted) == (QUEUED, "failure")

    pull.add_comment(30, f"/factory-approve {HEAD}")
    assert gate.main() == 0
    assert fake_app.counted == "success"

    pull.comments[30] = []
    assert gate.main() == 1
    assert fake_app.counted == "failure"


@pytest.mark.parametrize(
    "parents",
    [
        [],
        [HEAD],
        [MAIN],
        [HEAD, MAIN],
        [MAIN, AHEAD],
        [MAIN, HEAD, AHEAD],
        [MAIN, AHEAD, HEAD],
    ],
)
@pytest.mark.usefixtures("queue")
def test_the_queue_must_merge_the_newest_commit(
    pull: FakeGitHub, fake_app: FakeApp, parents: list[str]
) -> None:
    pull.parents[QUEUED] = parents
    assert gate.main() == 1
    assert (fake_app.checks[0]["head_sha"], fake_app.counted) == (QUEUED, "failure")


@pytest.mark.usefixtures("queue")
def test_a_push_after_the_queue_starts_fails(
    pull: FakeGitHub, fake_app: FakeApp
) -> None:
    pull.pulls[30]["head"]["sha"] = AHEAD
    assert gate.main() == 1
    assert fake_app.counted == "failure"


@pytest.mark.parametrize(
    "branch",
    [
        "main",
        f"x/{QUEUE_BRANCH}",
        f"{QUEUE_BRANCH}0",
        f"{QUEUE_BRANCH}\n",
        QUEUE_BRANCH.replace("/main/", "/other/"),
        QUEUE_BRANCH.replace("pr-30", "pr-030"),
        QUEUE_BRANCH.replace("pr-30", "pr-30/files?x="),
        QUEUE_BRANCH.replace("pr-30", "pr-31"),
    ],
)
def test_the_queue_branch_must_name_a_pull_request(
    queue: dict[str, Any],
    fake_app: FakeApp,
    branch: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    event = tmp_path / "other.json"
    event.write_text(json.dumps({"workflow_run": queue | {"head_branch": branch}}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    assert gate.main() == 1
    assert (fake_app.checks[0]["head_sha"], fake_app.counted) == (QUEUED, "failure")


@pytest.mark.usefixtures("queue")
def test_the_queue_needs_an_open_pull_request_into_main(
    pull: FakeGitHub, fake_app: FakeApp
) -> None:
    pull.pulls[30]["state"] = "closed"
    assert gate.main() == 1
    pull.pulls[30]["state"] = "open"
    pull.pulls[30]["base"]["ref"] = "other"
    assert gate.main() == 1
    assert [check["conclusion"] for check in fake_app.checks] == ["failure"] * 2


@pytest.mark.parametrize(
    "failing", ["/pulls/30", "/git/commits/", "/compare/", f"/git/trees/{QUEUED}"]
)
@pytest.mark.usefixtures("queue")
def test_the_queue_is_blocked_if_github_fails(
    pull: FakeGitHub, fake_app: FakeApp, failing: str
) -> None:
    pull.failing = failing
    assert gate.main() == 1
    assert fake_app.counted == "failure"


@pytest.mark.usefixtures("queue")
def test_the_queue_is_blocked_if_the_check_crashes(
    pull: FakeGitHub, fake_app: FakeApp
) -> None:
    pull.parents = {}
    with pytest.raises(KeyError):
        gate.main()
    assert fake_app.counted is None


# Only the queue's own job reports on a commit that the queue made


@pytest.fixture
def ordinary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, pull: FakeGitHub
) -> dict[str, Any]:
    """The ordinary job's event for the queue's commit."""
    pull.pulls[30]["head"]["sha"] = QUEUED
    event = tmp_path / "ordinary.json"
    event.write_text(json.dumps({"pull_request": pull.pulls[30]}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    return pull.pulls[30]


@pytest.mark.usefixtures("ordinary")
def test_a_commit_that_the_queue_did_not_make_is_reported(
    pull: FakeGitHub, fake_app: FakeApp
) -> None:
    # Only the start of a branch's name says that it's the queue's.
    pull.branches = {f"x/{QUEUE_BRANCH}": QUEUED, QUEUE_BRANCH: HEAD}
    assert gate.main() == 0
    assert fake_app.counted == "success"


@pytest.mark.parametrize("newest", [QUEUED, AHEAD])
def test_the_ordinary_job_leaves_the_queues_commit_alone(
    queue: dict[str, Any],
    ordinary: dict[str, Any],
    pull: FakeGitHub,
    fake_app: FakeApp,
    newest: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # When an older run starts again, the event still has the commit it had then.
    ordinary["head"]["sha"] = newest
    pull.branches = {QUEUE_BRANCH: QUEUED}
    assert gate.main() == 1
    assert fake_app.checks == []
    assert "only the queue's own job reports on it" in capsys.readouterr().out


@pytest.mark.usefixtures("ordinary")
def test_an_older_run_that_starts_again_leaves_the_queues_result(
    pull: FakeGitHub, fake_app: FakeApp
) -> None:
    app.Result(fake_app, QUEUED, "").finish(False, "Refused", "")
    pull.branches = {QUEUE_BRANCH: QUEUED}
    assert gate.main() == 1
    assert [check["conclusion"] for check in fake_app.checks] == ["failure"]


@pytest.mark.usefixtures("ordinary")
def test_nothing_is_reported_if_the_queues_branches_cannot_be_read(
    pull: FakeGitHub, fake_app: FakeApp
) -> None:
    pull.failing = "/git/matching-refs/"
    assert gate.main() == 1
    assert fake_app.checks == []


@pytest.mark.parametrize("failing", [None, "/git/matching-refs/"])
@pytest.mark.usefixtures("ordinary")
def test_the_queues_branches_are_read_again_before_the_result(
    monkeypatch: pytest.MonkeyPatch,
    pull: FakeGitHub,
    fake_app: FakeApp,
    failing: str | None,
) -> None:
    check = gate.check

    def change_during_check(*args: Any) -> gate.Report:
        report = check(*args)
        pull.branches = {QUEUE_BRANCH: QUEUED}
        pull.failing = failing
        return report

    monkeypatch.setattr(gate, "check", change_during_check)
    assert gate.main() == 1
    assert fake_app.counted is None


# The workflow


def test_only_the_real_queue_starts_the_queue_job() -> None:
    text = (WORKFLOWS / "factory-gate.yml").read_text(encoding="utf-8")
    workflow = yaml.safe_load(text)
    # YAML reads "on" as true.
    assert set(workflow[True]) == {"pull_request_target", "workflow_run"}
    assert workflow[True]["workflow_run"] == {
        "workflows": ["CI"],
        "types": ["requested"],
        "branches": ["gh-readonly-queue/main/**"],
    }
    jobs = workflow["jobs"]
    assert jobs["gate"]["if"] == "github.event_name == 'pull_request_target'"
    assert jobs["queue"]["if"] == (
        "github.event_name == 'workflow_run' && "
        "github.event.workflow_run.event == 'merge_group'"
    )
    assert jobs["queue"]["steps"] == jobs["gate"]["steps"]
    # A shared group would cancel a waiting check, and that merge would never finish.
    assert workflow["concurrency"] == {
        "group": "factory-gate-${{ github.event.pull_request.number || "
        "github.event.workflow_run.head_sha }}",
        "cancel-in-progress": False,
    }


def test_only_the_gate_step_can_read_the_key() -> None:
    users = []
    for path in WORKFLOWS.glob("*.y*ml"):
        text = path.read_text(encoding="utf-8")
        for job in yaml.safe_load(text)["jobs"].values():
            environment = job.get("environment")
            if isinstance(environment, dict):
                environment = environment["name"]
            # An expression could name the gate's environment without showing it.
            assert "${{" not in (environment or "")
            if (environment or "").lower() == "factory-gate":
                users.append(path.name)
        if path.name != "factory-gate.yml":
            assert app.KEY_VARIABLE not in text
    text = (WORKFLOWS / "factory-gate.yml").read_text(encoding="utf-8")
    jobs = yaml.safe_load(text)["jobs"].values()
    assert users == ["factory-gate.yml"] * len(jobs)
    assert text.count(f"secrets.{app.KEY_VARIABLE}") == len(jobs)
    for job in jobs:
        assert app.KEY_VARIABLE in job["steps"][-1]["env"]
        assert job["steps"][-1]["run"] == "python -m factory.gate"
