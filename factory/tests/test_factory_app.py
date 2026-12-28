import base64
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

from factory import app, gate
from factory.github import GitHub, GitHubError
from factory.tests.fakes import HEAD, REPO, FakeApp, FakeGitHub, changed

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
API = "https://api.invalid"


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
    github.add_pull(30, [changed("docs/plan.md")])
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
    assert "Design #12 doesn't have" in output["summary"]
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
    assert "No design was approved for this" in output["summary"]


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


# The workflow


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
    assert users == ["factory-gate.yml"]

    text = (WORKFLOWS / "factory-gate.yml").read_text(encoding="utf-8")
    steps = yaml.safe_load(text)["jobs"]["gate"]["steps"]
    assert text.count(f"secrets.{app.KEY_VARIABLE}") == 1
    assert app.KEY_VARIABLE in steps[-1]["env"]
    assert steps[-1]["run"] == "python -m factory.gate"
