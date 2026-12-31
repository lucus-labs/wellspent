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
MERGE_MODES = ("report", "merge")

FEATURE_ROOTS = ("src/api/app/features/", "src/web/src/features/")


@dataclass(frozen=True)
class Change:
    """One entry from GitHub's list of changed files."""

    path: str
    status: str
    old_path: str | None = None


def same_login(user: dict[str, Any] | None, login: str) -> bool:
    return bool(user and str(user.get("login", "")).lower() == login.lower())


class SettingsError(Exception):
    """The merge settings aren't complete, or say something the code doesn't know."""


def _compile(patterns: list[str], flags: int = 0) -> re.Pattern[str]:
    return re.compile(
        "|".join(
            glob.translate(pattern, recursive=True, include_hidden=True, seps="/")
            for pattern in patterns
        ),
        flags,
    )


class MergeRules:
    """What could merge by itself. Anything missing or unknown is an error.

    So a setting that's new, or spelled wrong, never lets something merge.
    """

    LISTS = ("allowed", "styling_only", "wait", "new_folders_wait")
    WORDS = ("money", "deleting")

    def __init__(self, data: Any) -> None:
        if not isinstance(data, dict):
            raise SettingsError("There are no `merge` settings.")
        expected = {"mode", "tier_3", "stories", "words", *self.LISTS}
        if wrong := sorted(expected ^ data.keys()):
            raise SettingsError(f"Missing or unknown: {', '.join(map(str, wrong))}.")
        if data["mode"] not in MERGE_MODES:
            raise SettingsError("`mode` can only be `report` or `merge`.")
        if not isinstance(data["tier_3"], bool):
            raise SettingsError("`tier_3` must be true or false.")
        if not isinstance(data["stories"], bool):
            raise SettingsError("`stories` must be true or false.")
        words = data["words"]
        if not isinstance(words, dict) or words.keys() != set(self.WORDS):
            raise SettingsError(f"`words` needs exactly {' and '.join(self.WORDS)}.")
        for name, items in [*words.items(), *((n, data[n]) for n in self.LISTS)]:
            if (
                not isinstance(items, list)
                or not items
                or not all(isinstance(item, str) and item.strip() for item in items)
            ):
                raise SettingsError(f"`{name}` must be a list of text.")

        self.mode: str = data["mode"]
        self.tier_3: bool = data["tier_3"]
        self.stories: bool = data["stories"]
        self.allowed = _compile(data["allowed"])
        self.styling_only = _compile(data["styling_only"])
        self.wait = _compile(data["wait"], re.IGNORECASE)
        self.new_folders: list[str] = data["new_folders_wait"]
        self.words: dict[str, list[str]] = words

    def folder_that_must_exist(self, path: str) -> str | None:
        """Return the folder this file is in, if new ones like it have to wait."""
        parts = path.split("/")
        for pattern in self.new_folders:
            depth = pattern.count("/") + 1
            folder = "/".join(parts[:depth])
            if len(parts) > depth and _compile([pattern], re.IGNORECASE).match(folder):
                return folder
        return None


class Policy:
    def __init__(self, data: dict[str, Any]) -> None:
        self.owner: str = data["owner"]
        self.labels: dict[str, str] = data["labels"]
        self.required_checks: list[str] = data["required_checks"]
        self.picker: dict[str, Any] = data["picker"]
        self.cord: dict[str, Any] = data["cord"]
        self.areas: list[dict[str, Any]] = data["areas"]
        self._merge: Any = data.get("merge")
        self._repeated: list[str] = []
        # Strict rules ignore case, because Factory/ and factory/ are the same folder
        # on a Mac. Open rules don't, so an odd spelling is guarded rather than open.
        self._area_paths = [
            _compile(area["paths"], re.IGNORECASE) for area in self.areas
        ]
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
        repeated: list[str] = []

        def once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            names = [name for name, _ in pairs]
            repeated.extend(name for name in set(names) if names.count(name) > 1)
            return dict(pairs)

        text = POLICY_FILE.read_text(encoding="utf-8")
        policy = cls(json.loads(text, object_pairs_hook=once))
        policy._repeated = sorted(repeated)
        return policy

    def merge_rules(self) -> MergeRules:
        """Read the merge settings. The gate doesn't use them, so they can't stop it."""
        if self._repeated:
            raise SettingsError(f"Written twice: {', '.join(self._repeated)}.")
        return MergeRules(self._merge)

    def is_test(self, path: str) -> bool:
        return bool(self._new_tests.match(path))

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
