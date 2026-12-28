"""Sort changed files into tiers using policy.json."""

from __future__ import annotations

import glob
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

POLICY_FILE = Path(__file__).with_name("policy.json")
NEVER = 99

FEATURE_ROOTS = ("src/api/app/features/", "src/web/src/features/")


@dataclass(frozen=True)
class Change:
    """One entry from GitHub's list of changed files."""

    path: str
    status: str
    old_path: str | None = None


def same_login(user: dict[str, Any] | None, login: str) -> bool:
    return bool(user and str(user.get("login", "")).lower() == login.lower())


def _compile(patterns: list[str], flags: int = 0) -> re.Pattern[str]:
    return re.compile(
        "|".join(
            glob.translate(pattern, recursive=True, include_hidden=True, seps="/")
            for pattern in patterns
        ),
        flags,
    )


class Policy:
    def __init__(self, data: dict[str, Any]) -> None:
        self.owner: str = data["owner"]
        self.labels: dict[str, str] = data["labels"]
        self.required_checks: list[str] = data["required_checks"]
        self.picker: dict[str, Any] = data["picker"]
        self.areas: list[dict[str, Any]] = data["areas"]
        self._area_paths = [_compile(area["paths"]) for area in self.areas]
        # Strict rules ignore case, because Factory/ and factory/ are the same folder
        # on a Mac. Open rules don't, so an odd spelling is guarded rather than open.
        self._never = _compile(data["never"], re.IGNORECASE)
        self._never_exceptions = _compile(data["never_exceptions"])
        self._owner_only = _compile(data["tiers"]["3"], re.IGNORECASE)
        self._guarded = _compile(data["always_guarded"], re.IGNORECASE)
        self._new_tests = _compile(data["new_test_files"])
        self._open = [
            (0, _compile(data["tiers"]["0"])),
            (1, _compile(data["tiers"]["1"])),
        ]

    @classmethod
    def load(cls) -> Policy:
        return cls(json.loads(POLICY_FILE.read_text(encoding="utf-8")))

    def is_never(self, path: str) -> bool:
        return bool(
            self._never.match(path) and not self._never_exceptions.fullmatch(path)
        )

    def _tier_of_path(self, path: str, *, removed: bool = False) -> int:
        # Deleting a file that should never have been added is allowed.
        if not removed and self.is_never(path):
            return NEVER
        if self._owner_only.match(path):
            return 3
        if self._guarded.match(path):
            return 2
        return next((tier for tier, rule in self._open if rule.match(path)), 2)

    def is_open(self, path: str) -> bool:
        return self._tier_of_path(path) < 2

    def tier_of(self, change: Change) -> int:
        """Return the highest tier of the new path and, for a move, the old one."""
        if (
            change.status == "added"
            and self._new_tests.match(change.path)
            and not self.is_never(change.path)
            and not self._owner_only.match(change.path)
            and not self._guarded.match(change.path)
        ):
            return 0
        tier = self._tier_of_path(change.path, removed=change.status == "removed")
        if change.old_path is not None:
            tier = max(tier, self._tier_of_path(change.old_path))
        return tier

    def tier_of_folder(self, folder: str) -> int:
        """Return the tier for work planned in a folder (or a single file)."""
        content = f"{folder}/file"
        inside = self._tier_of_path(content)
        itself = self._tier_of_path(folder)
        # A "folder/**" rule doesn't match the folder's own name, and a rule for one
        # file doesn't match anything inside it. Go by the one that a rule covers.
        if itself == 2 and not self._guarded.match(folder):
            itself = inside
        elif inside == 2 and not self._guarded.match(content):
            inside = itself
        return max(inside, itself)

    def areas_for(self, paths: set[str]) -> list[dict[str, Any]]:
        return [
            area
            for area, rule in zip(self.areas, self._area_paths, strict=True)
            if any(rule.match(path) for path in paths)
        ]


def folders_in(body: str | None) -> list[str]:
    """Read the paths listed under an issue form's "Folders" heading."""
    section = re.search(
        r"^### Folders[^\n]*\n(.*?)(?=^### |\Z)",
        (body or "").replace("\r\n", "\n"),
        re.MULTILINE | re.DOTALL,
    )
    if not section:
        return []
    folders = []
    for line in section.group(1).splitlines():
        folder = re.sub(r"^[-*]\s+", "", line.strip()).strip("`").strip()
        folder = re.sub(r"(/\*{1,2})?/*$", "", folder)
        if folder:
            folders.append(folder)
    return folders


def is_plain_path(folder: str) -> bool:
    return bool(
        re.fullmatch(r"[\w.@-]+(/[\w.@-]+)*", folder)
        and not {".", ".."} & set(folder.split("/"))
    )


def is_under(path: str, folder: str) -> bool:
    return path == folder or path.startswith(f"{folder}/")


def feature_names(paths: list[str]) -> set[str]:
    """Return feature names, treating the API and web sides as one feature."""
    names = set()
    for path in paths:
        for root in FEATURE_ROOTS:
            if path.startswith(root):
                name = path.removeprefix(root).split("/", 1)[0]
                if name and "." not in name:
                    names.add(name.replace("-", "_").lower())
    return names
