"""Checks on the scan's verdicts. CI runs the real scanner and its self-test."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import scan_secrets
from scripts.scan_secrets import ScanError, git, make_repository, scan_files

CLEAN = "echo '2 commits scanned.'; echo 'no leaks found'"


def use_scanner(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, script: str) -> None:
    program = tmp_path / "gitleaks"
    program.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setenv("GITLEAKS", str(program))


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    root = tmp_path / "repository"
    root.mkdir()
    make_repository(root, "one\n", "two\n")
    return root


def test_clean_scan_reports_how_much_was_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, repository: Path
) -> None:
    use_scanner(monkeypatch, tmp_path, CLEAN)
    assert scan_secrets.scan_history(repository)[::2] == (False, 2)
    assert scan_files(repository)[::2] == (False, 2)


@pytest.mark.parametrize(
    "script",
    [
        "echo '0 commits scanned.'; echo 'no leaks found'",
        "echo 'no leaks found'",
        "echo 'unknown flag'; exit 1",
        "exit 0",
        "exit 126",
    ],
)
def test_empty_or_broken_scan_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, repository: Path, script: str
) -> None:
    use_scanner(monkeypatch, tmp_path, script)
    with pytest.raises(ScanError):
        scan_secrets.scan_history(repository)


def test_missing_scanner_fails(
    monkeypatch: pytest.MonkeyPatch, repository: Path
) -> None:
    monkeypatch.setenv("GITLEAKS", "/nonexistent/gitleaks")
    with pytest.raises(ScanError, match="not installed"):
        scan_files(repository)


def test_partial_history_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, repository: Path
) -> None:
    use_scanner(monkeypatch, tmp_path, CLEAN)
    shallow = tmp_path / "shallow"
    git(tmp_path, "clone", "--quiet", "--depth=1", repository.as_uri(), str(shallow))
    with pytest.raises(ScanError, match="only part"):
        scan_secrets.scan_history(shallow)


def test_git_attributes_cannot_hide_a_file(tmp_path: Path, repository: Path) -> None:
    copy = tmp_path / "copy"
    copy.mkdir()
    assert scan_secrets.copy_committed_files(repository, copy) == 2
    assert (copy / "settings.txt").read_text(encoding="utf-8") == "two\n"
    assert "+two" in git(repository, "log", "-p", *scan_secrets.HISTORY.split())


def test_repository_with_no_files_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, repository: Path
) -> None:
    use_scanner(monkeypatch, tmp_path, CLEAN)
    git(repository, "rm", "--quiet", "-r", ".")
    git(
        repository,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--quiet",
        "--message=Empty",
    )
    with pytest.raises(ScanError, match="no files"):
        scan_files(repository)


@pytest.mark.parametrize(
    ("script", "expected"),
    [
        (CLEAN, "missed a fake secret"),
        ("echo '2 commits scanned.'; echo 'leaks found: 1'; exit 1", "Secrets found"),
    ],
)
def test_whole_scan_fails_when_it_should(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    repository: Path,
    script: str,
    expected: str,
) -> None:
    use_scanner(monkeypatch, tmp_path, script)
    monkeypatch.setattr(scan_secrets, "ROOT", repository)
    assert scan_secrets.main() == 1
    assert expected in capsys.readouterr().out
