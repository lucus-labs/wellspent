"""The container's start script, with stand-ins for the programs that it runs."""

import os
import shutil
import signal
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

START = Path(__file__).resolve().parents[1] / "start.sh"
PRIVATE = "made-up-private-setting"

# Each stand-in writes what happened to "events", and stops when it's asked to.
RUN = """
here=$(dirname "$0")
say() { echo "$*" >> "$here/events"; }
trap 'say "$name stopped"; exit 0' TERM
[ ! -e "$here/$name-ignores-stop" ] || trap 'say "$name was asked to stop"' TERM
say "$name started"
while [ ! -e "$here/end-$name" ]; do sleep 0.05; done
say "$name ended"
exit 0
"""
STAND_INS = {
    "envsubst": 'echo "[$PUBLIC_PATH]" $TRUSTED_PROXY_ENTRIES "[$PREFIX_REDIRECT]"',
    "python": """
here=$(dirname "$0")
if [ "$1" = -c ]; then [ -e "$here/api-answers" ]; exit; fi
echo "$1" >> "$here/events"
if [ -e "$here/slow-update" ]; then name=update; """
    + RUN.strip()
    + """
fi
exit "$(cat "$here/update-code")"
""",
    "uvicorn": 'name=api; echo "$*" > "$(dirname "$0")/api-options"' + RUN,
    "nginx": 'name=nginx; echo "[$PRIVATE][$PUBLIC_BASE_URL]" > "$(dirname "$0")/seen"'
    + RUN,
}


class Container:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        shutil.copy(START, folder / "start.sh")
        (folder / "nginx.conf.template").touch()
        self.programs = folder / "programs"
        self.programs.mkdir()
        for name, text in STAND_INS.items():
            (self.programs / name).write_text(f"#!/bin/sh\n{text}\n")
            (self.programs / name).chmod(0o755)
        self.has("events", "api-answers")
        self.has("update-code", text="0")
        self.process: subprocess.Popen[str] | None = None

    def has(self, *names: str, text: str = "") -> None:
        for name in names:
            (self.programs / name).write_text(text)

    def start(self, **settings: str) -> subprocess.Popen[str]:
        path = f"{self.programs}{os.pathsep}{os.environ['PATH']}"
        self.process = subprocess.Popen(
            ["sh", str(self.folder / "start.sh")],
            env={"PATH": path, "PRIVATE": PRIVATE, **settings},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        return self.process

    @property
    def events(self) -> list[str]:
        return (self.programs / "events").read_text().splitlines()

    def wait_for(self, event: str) -> None:
        end = time.monotonic() + 20
        while event not in self.events:
            assert time.monotonic() < end, f"{event} never happened: {self.events}"
            time.sleep(0.02)


@pytest.fixture
def container(tmp_path: Path) -> Iterator[Container]:
    container = Container(tmp_path)
    yield container
    # A failed test may leave a stand-in running.
    container.has("end-update", "end-api", "end-nginx")
    if container.process:
        container.process.kill()
        container.process.communicate()


def test_the_api_trusts_only_nginx(container: Container) -> None:
    """N6. FORWARDED_ALLOW_IPS names the owner's proxy, so Uvicorn must not use it."""
    container.start(FORWARDED_ALLOW_IPS="172.31.0.9")
    container.wait_for("nginx started")
    assert (container.programs / "api-options").read_text().split() == [
        "app.main:app",
        *["--host", "127.0.0.1", "--port", "8000", "--proxy-headers"],
        *["--forwarded-allow-ips", "127.0.0.1", "--no-access-log"],
    ]


def test_nginx_gets_no_settings(container: Container) -> None:
    container.start(PUBLIC_BASE_URL="https://money.example.com")
    container.wait_for("nginx started")
    assert (container.programs / "seen").read_text() == "[][]\n"


@pytest.mark.parametrize("name", [signal.SIGTERM, signal.SIGINT])
def test_a_stop_signal_reaches_both_programs(
    container: Container, name: signal.Signals
) -> None:
    process = container.start()
    container.wait_for("nginx started")
    process.send_signal(name)
    assert process.wait(20) == 0
    assert {"api stopped", "nginx stopped"} <= set(container.events)


@pytest.mark.parametrize("name", ["api", "nginx"])
def test_a_program_that_ignores_the_stop_signal_is_an_error(
    container: Container, name: str
) -> None:
    container.has(f"{name}-ignores-stop")
    process = container.start()
    container.wait_for("nginx started")
    process.send_signal(signal.SIGTERM)
    assert process.wait(30) == 1
    assert f"{name} was asked to stop" in container.events
    # Reading the messages waits for the stand-in that's still running.
    container.has(f"end-{name}")
    assert process.stderr is not None
    assert "didn't stop when asked" in process.stderr.read()


@pytest.mark.parametrize(
    ("ends", "other", "message"),
    [
        ("api", "nginx", "The API stopped, so Wellspent is stopping too."),
        ("nginx", "api", "Nginx stopped, so Wellspent is stopping too."),
    ],
)
def test_the_container_stops_with_an_error_when_a_program_does(
    container: Container, ends: str, other: str, message: str
) -> None:
    process = container.start()
    container.wait_for("nginx started")
    container.has(f"end-{ends}")
    _, errors = process.communicate(timeout=20)
    assert process.returncode == 1
    assert errors.strip() == message
    assert container.events[-1] == f"{other} stopped"


def test_a_failed_update_starts_nothing(container: Container) -> None:
    container.has("update-code", text="1")
    process = container.start()
    assert process.wait(20) == 1
    assert process.stderr is not None
    assert "The database wasn't updated, so Wellspent didn't start." in (
        process.stderr.read()
    )
    assert container.events == ["update_database.py"]


def test_a_stop_during_the_update_ends_it_and_starts_nothing(
    container: Container,
) -> None:
    container.has("slow-update")
    process = container.start()
    container.wait_for("update started")
    process.send_signal(signal.SIGTERM)
    assert process.wait(20) == 0
    assert container.events == [
        "update_database.py",
        "update started",
        "update stopped",
    ]


def test_a_stop_while_waiting_for_the_api_ends_it(container: Container) -> None:
    (container.programs / "api-answers").unlink()
    process = container.start()
    container.wait_for("api started")
    process.send_signal(signal.SIGTERM)
    assert process.wait(20) == 0
    assert container.events[-1] == "api stopped"
    assert "nginx started" not in container.events


def test_an_api_that_never_answers_ends_the_wait_when_it_stops(
    container: Container,
) -> None:
    (container.programs / "api-answers").unlink()
    container.has("end-api")
    process = container.start()
    _, errors = process.communicate(timeout=20)
    assert process.returncode == 1
    assert "The API stopped before it answered" in errors
    assert "nginx started" not in container.events


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("", "[]"),
        ("http://a.test", "[]"),
        ("https://a.test/", "[]"),
        ("https://a.test/money//", "[/money]"),
        ("https://a.test/my/money.app_1~-", "[/my/money.app_1~-]"),
        ("https://a.test/...", "[/...]"),
    ],
)
def test_a_public_address_that_works(
    container: Container, url: str, expected: str
) -> None:
    container.start(PUBLIC_BASE_URL=url)
    container.wait_for("nginx started")
    settings = (container.folder / "nginx.conf").read_text().strip()
    path = expected.strip("[]")
    redirect = f"location = {path} {{ return 308 {path}/; }}" if path else ""
    assert settings == f"{expected} 127.0.0.1 1; ::1 1; [{redirect}]"


@pytest.mark.parametrize(
    "path",
    [
        *[
            "/a//b",
            "/a/./b",
            "/a/../b",
            "/a/.",
            "/a/..",
            "/a b",
            "/a;b",
            "/a?b",
            "/a#b",
        ],
        *["/a%20", "/{a}", "/$PATH", "/`id`", "/*", "/a\nb", "/é"],
    ],
)
def test_a_public_address_with_an_unsafe_path_is_refused(
    container: Container, path: str
) -> None:
    process = container.start(PUBLIC_BASE_URL=f"https://a.test{path}")
    _, errors = process.communicate(timeout=20)
    assert process.returncode == 1
    assert errors == "PUBLIC_BASE_URL contains an invalid path\n"
    assert container.events == []


@pytest.mark.parametrize("url", ["ftp://a.test", "a.test", "HTTPS://a.test", " "])
def test_a_public_address_must_be_a_web_address(container: Container, url: str) -> None:
    process = container.start(PUBLIC_BASE_URL=url)
    _, errors = process.communicate(timeout=20)
    assert process.returncode == 1
    assert errors == "PUBLIC_BASE_URL must be an absolute HTTP(S) URL\n"
    assert container.events == []


@pytest.mark.parametrize(
    ("addresses", "expected"),
    [
        ("", "127.0.0.1 1; ::1 1;"),
        ("10.0.0.0/8", "10.0.0.0/8 1;"),
        ("10.0.0.1, fe80::/10", "10.0.0.1 1; fe80::/10 1;"),
        ("10.0.0.1 10.0.0.2,", "10.0.0.1 1; 10.0.0.2 1;"),
    ],
)
def test_trusted_addresses_that_work(
    container: Container, addresses: str, expected: str
) -> None:
    container.start(FORWARDED_ALLOW_IPS=addresses)
    container.wait_for("nginx started")
    settings = (container.folder / "nginx.conf").read_text().strip()
    assert settings == f"[] {expected} []"


@pytest.mark.parametrize(
    "addresses",
    [
        *["*", "host", "10.0.0.1;", "10.0.0.1 1; default 1", "$PATH", "?", "10.0.0.*"],
        *[",", " ", "10.0.0.1,,10.0.0.2", ",10.0.0.1", "10.0.0.1\n10.0.0.2"],
    ],
)
def test_trusted_addresses_that_are_refused(
    container: Container, addresses: str
) -> None:
    process = container.start(FORWARDED_ALLOW_IPS=addresses)
    _, errors = process.communicate(timeout=20)
    assert process.returncode == 1
    assert errors.startswith("FORWARDED_ALLOW_IPS must contain")
    assert container.events == []
