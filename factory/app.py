"""Report the gate's result from its own GitHub App.

Only this App can create or change its checks, so other workflows can't. The private
key and the token stay in memory: never print them or pass them as arguments.
"""

import base64
import json
import os
import re
import subprocess
import time
from typing import Any

from factory.github import GitHub, GitHubError

RESULT_NAME = "Factory result"
KEY_VARIABLE = "FACTORY_APP_PRIVATE_KEY"
ID_VARIABLE = "FACTORY_APP_ID"
MERGE_KEY_VARIABLE = "FACTORY_MERGE_APP_PRIVATE_KEY"
MERGE_ID_VARIABLE = "FACTORY_MERGE_APP_ID"
MAX_SUMMARY = 60_000


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _sign(message: bytes, private_key: str) -> bytes:
    key = private_key.strip().encode() + b"\n"
    # A real key is under 4 KB. More could fill the pipe and wait forever.
    if len(key) > 16_000:
        raise GitHubError(f"{KEY_VARIABLE} isn't a private key.")
    reader, writer = os.pipe()
    try:
        with os.fdopen(writer, "wb") as pipe:
            pipe.write(key)
        signed = subprocess.run(
            [
                *("openssl", "dgst", "-sha256", "-passin", "pass:"),
                *("-sign", f"/dev/fd/{reader}"),
            ],
            input=message,
            check=False,
            capture_output=True,
            pass_fds=(reader,),
            env={},
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        raise GitHubError("Couldn't run openssl to sign in as the App.") from None
    finally:
        os.close(reader)
    if signed.returncode or not signed.stdout:
        raise GitHubError(f"{KEY_VARIABLE} isn't a private key that openssl can use.")
    return signed.stdout


def app_token(app_id: str, private_key: str, now: int) -> str:
    """Return a token that proves this is the App, valid for a few minutes."""
    header = {"alg": "RS256", "typ": "JWT"}
    # GitHub suggests starting a minute early in case the clocks differ.
    claims = {"iat": now - 60, "exp": now + 300, "iss": app_id}
    message = ".".join(_encode(json.dumps(part).encode()) for part in (header, claims))
    return f"{message}.{_encode(_sign(message.encode(), private_key))}"


def _installation_client(
    id_name: str,
    key_name: str,
    repo: str,
    api_url: str,
    permissions: dict[str, str],
) -> GitHub:
    """Return a client for one App's installation, limited to these permissions."""
    app_id = os.environ.get(id_name, "").strip()
    private_key = os.environ.pop(key_name, "")
    if not private_key.strip() or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", app_id):
        raise GitHubError(f"{id_name} or {key_name} is missing or invalid.")

    app = GitHub(app_token(app_id, private_key, int(time.time())), repo, api_url)
    installation = int(app.get("/installation")["id"])
    answer = app.request(
        "POST",
        f"/app/installations/{installation}/access_tokens",
        {"repositories": [repo.split("/")[1]], "permissions": permissions},
    )
    if not isinstance(answer, dict) or not answer.get("token"):
        raise GitHubError("GitHub didn't give the App a token.")
    return GitHub(answer["token"], repo, api_url)


def sign_in(repo: str, api_url: str) -> GitHub:
    """Return a client that can only write checks, and only in this repository."""
    return _installation_client(
        ID_VARIABLE, KEY_VARIABLE, repo, api_url, {"checks": "write"}
    )


def merger_sign_in(repo: str, api_url: str) -> GitHub:
    """Return the merger App's client. Only the merge job asks, and only in `merge` mode."""
    return _installation_client(
        MERGE_ID_VARIABLE,
        MERGE_KEY_VARIABLE,
        repo,
        api_url,
        {"contents": "write", "pull_requests": "write", "issues": "read"},
    )


class Result:
    """The App's check on one commit. It blocks from creation until it passes."""

    def __init__(self, app: GitHub, head_sha: str, details_url: str) -> None:
        self._app = app
        # Always create a check. GitHub counts the newest one with this name, but
        # ignores a request to set a finished check back to in progress.
        answer = app.request(
            "POST",
            f"/repos/{app.repo}/check-runs",
            {
                "name": RESULT_NAME,
                "head_sha": head_sha,
                "status": "in_progress",
                "details_url": details_url,
            },
        )
        self._id = self._confirmed(answer, "in_progress", None)

    def finish(self, passed: bool, title: str, summary: str) -> None:
        conclusion = "success" if passed else "failure"
        answer = self._app.request(
            "PATCH",
            f"/repos/{self._app.repo}/check-runs/{self._id}",
            {
                "status": "completed",
                "conclusion": conclusion,
                "output": {
                    "title": title,
                    "summary": summary[:MAX_SUMMARY],
                },
            },
        )
        self._confirmed(answer, "completed", conclusion)

    @staticmethod
    def _confirmed(answer: Any, status: str, conclusion: str | None) -> int:
        if (
            not isinstance(answer, dict)
            or answer.get("status") != status
            or answer.get("conclusion") != conclusion
        ):
            raise GitHubError(f"GitHub didn't record {RESULT_NAME} as {status}.")
        return int(answer["id"])


def sign_out(app: GitHub) -> None:
    """End the token early. It expires within an hour if this fails."""
    try:
        app.request("DELETE", "/installation/token")
    except GitHubError as error:
        print(f"Couldn't end the App's token early: {error}")
