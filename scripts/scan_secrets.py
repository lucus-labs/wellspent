"""Scan every commit and every current file for secrets.

The scan proves itself first: it plants a random fake token in a temporary
repository and stops if the scanner misses it. It also fails if it read nothing.
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import string
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOUND = 1
# Merge commits are included, because a secret can be added while merging. --text
# stops a .gitattributes file from hiding a file's contents.
HISTORY = "--full-history --diff-merges=first-parent --text HEAD"
COMMITS_SCANNED = re.compile(r"(\d+) commits scanned")


class ScanError(Exception):
    pass


def git(root: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ScanError(f"git {arguments[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def gitleaks(mode: str, target: Path, *options: str) -> tuple[bool, str]:
    """Return whether secrets were found, and the scanner's redacted output."""
    program = shutil.which(os.environ.get("GITLEAKS", "gitleaks"))
    if not program:
        raise ScanError("gitleaks is not installed")
    result = subprocess.run(
        [
            program,
            mode,
            str(target),
            "--redact",
            "--verbose",
            "--no-banner",
            "--no-color",
            "--ignore-gitleaks-allow",
            f"--exit-code={FOUND}",
            *options,
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=target,
    )
    output = result.stdout + result.stderr
    # Exit code 1 also covers some scanner errors, so look for its own verdict.
    if result.returncode == FOUND and "leaks found" in output:
        return True, output
    if result.returncode == 0 and "no leaks found" in output:
        return False, output
    raise ScanError(f"gitleaks did not finish:\n{output}")


def scan_history(root: Path) -> tuple[bool, str, int]:
    if git(root, "rev-parse", "--is-shallow-repository") != "false":
        raise ScanError("only part of the history was fetched")
    found, output = gitleaks("git", root, f"--log-opts={HISTORY}")
    match = COMMITS_SCANNED.search(output)
    commits = int(match[1]) if match else 0
    if not commits:
        raise ScanError("no commits were scanned")
    return found, output, commits


def scan_files(root: Path) -> tuple[bool, str, int]:
    """Scan the committed files, not whatever else is in the folder."""
    with tempfile.TemporaryDirectory() as folder:
        files = Path(folder)
        count = copy_committed_files(root, files)
        if not count:
            raise ScanError("no files were scanned")
        found, output = gitleaks("dir", files)
        return found, output, count


def copy_committed_files(root: Path, target: Path) -> int:
    """Copy files straight from git, because git archive obeys .gitattributes."""
    count = 0
    for entry in git(root, "ls-tree", "-r", "-z", "HEAD").split("\0"):
        if not entry:
            continue
        details, name = entry.split("\t", 1)
        _, kind, object_id = details.split()
        if kind != "blob":
            raise ScanError(f"{name!r} is a submodule, so its files can't be scanned")
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as file:
            subprocess.run(
                ["git", "-C", str(root), "cat-file", "blob", object_id],
                check=True,
                stdout=file,
            )
        count += 1
    return count


def fake_token() -> str:
    alphabet = string.ascii_letters + string.digits
    return "ghp_" + "".join(secrets.choice(alphabet) for _ in range(36))


def make_repository(root: Path, *versions: str) -> None:
    """Commit each version of one file in turn."""
    git(root, "init", "--quiet")
    # Both scans must still see the file when these settings try to hide it.
    (root / ".gitattributes").write_text("* -diff export-ignore\n", encoding="utf-8")
    for number, text in enumerate(versions):
        (root / "settings.txt").write_text(text, encoding="utf-8")
        git(root, "add", ".")
        git(
            root,
            "-c",
            "user.name=Secret scan",
            "-c",
            "user.email=scan@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "--quiet",
            f"--message=Version {number}",
        )


def prove_scanner_works() -> None:
    planted = f"token = {fake_token()}\n"
    with tempfile.TemporaryDirectory() as folder:
        make_repository(Path(folder), planted, "token removed\n")
        if not scan_history(Path(folder))[0]:
            raise ScanError("the scanner missed a fake secret in an old commit")
    with tempfile.TemporaryDirectory() as folder:
        make_repository(Path(folder), planted)
        if not scan_files(Path(folder))[0]:
            raise ScanError("the scanner missed a fake secret in a file")


def main() -> int:
    try:
        prove_scanner_works()
        print("Self-test passed: a planted fake secret was caught.")
        in_history, history_output, commits = scan_history(ROOT)
        in_files, files_output, files = scan_files(ROOT)
    except ScanError as error:
        print(f"Secret scan failed: {error}")
        return 1

    print(f"Scanned {commits} commits and {files} files.")
    if in_history or in_files:
        print(history_output if in_history else files_output)
        print("Secrets found. Revoke them first: deleting the text is not enough.")
        return 1
    print("No secrets found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
