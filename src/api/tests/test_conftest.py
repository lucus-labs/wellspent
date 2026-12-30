"""A failing test must not print the test database's password."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

API = Path(__file__).resolve().parents[1]
FAILING = """
import os

def test_connect(database_url):
    pass

def test_environment():
    os.environ["NOT_SET"]
"""


def run_failing_tests(
    folder: Path, address: str, *options: str, **settings: str
) -> subprocess.CompletedProcess[str]:
    (folder / "test_failing.py").write_text(FAILING, encoding="utf-8")
    temporary = folder / "temporary"
    temporary.mkdir()
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "conftest", *options, str(folder)],
        cwd=folder,
        env={
            "PATH": os.environ["PATH"],
            "PYTHONPATH": str(API),
            "TMPDIR": str(temporary),
            "TEST_DATABASE_URL": address,
            **settings,
        },
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("options", [["-n", "2"], ["-n", "0", "-vv", "--showlocals"]])
def test_a_failure_does_not_print_the_password(
    tmp_path: Path, options: list[str]
) -> None:
    # Nothing listens on port 1, so connecting fails.
    address = "postgresql://tester:made-up%3Avalue@127.0.0.1:1/example"

    result = run_failing_tests(tmp_path, address, *options)

    assert "1 failed, 1 error" in result.stdout, result.stdout + result.stderr
    assert "made-up" not in result.stdout + result.stderr
    assert "postgresql://tester@127.0.0.1:1/example" in result.stdout
    assert "port 1 failed: " in result.stdout
    assert list((tmp_path / "temporary").glob("wellspent_test_*")) == []


def test_a_failure_does_not_print_a_password_set_separately(tmp_path: Path) -> None:
    address = "postgresql://tester@127.0.0.1:1/example"

    # pytest prints the whole environment only with both of these.
    options = ["-n", "0", "-vv", "--showlocals"]
    result = run_failing_tests(tmp_path, address, *options, PGPASSWORD="made-up")

    assert "1 failed, 1 error" in result.stdout, result.stdout + result.stderr
    assert "made-up" not in result.stdout + result.stderr


@pytest.mark.parametrize(
    "address",
    [
        "postgresql://tester:x@made-up@127.0.0.1:1/example",
        "postgresql://tester:x@y/made-up@127.0.0.1:1/example",
        "postgresql://test/er:made-up@127.0.0.1:1/example",
        "postgresql://tester:made-up@value:x@127.0.0.1:made-up/example",
        "postgresql://tester@127.0.0.1:1/example?password=made-up",
        "postgresql://tester@127.0.0.1:1/example?sslpassword=made-up",
        "postgresql://tester@127.0.0.1:1/example?PASSWORD=made-up",
        "host=127.0.0.1 password=made-up",
    ],
)
def test_an_address_that_would_show_the_password_is_refused(
    tmp_path: Path, address: str
) -> None:
    result = run_failing_tests(tmp_path, address, "-n", "0", "--showlocals")

    assert result.returncode == pytest.ExitCode.USAGE_ERROR
    assert "TEST_DATABASE_URL must look like" in result.stderr
    assert "made-up" not in result.stdout + result.stderr


def test_a_refused_address_is_not_printed_when_the_file_loads_late(
    tmp_path: Path,
) -> None:
    # Without a path to the tests, pytest loads conftest.py while it collects them.
    tests = tmp_path / "api"
    tests.mkdir()
    (tests / "conftest.py").write_bytes((API / "conftest.py").read_bytes())
    (tests / "test_failing.py").write_text(FAILING, encoding="utf-8")

    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-n", "0", "-vv", "--showlocals"],
        cwd=tmp_path,
        env={
            "PATH": os.environ["PATH"],
            "TEST_DATABASE_URL": "postgresql://tester:x@made-up@127.0.0.1:1/example",
        },
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "TEST_DATABASE_URL must look like" in result.stdout
    assert "made-up" not in result.stdout + result.stderr
