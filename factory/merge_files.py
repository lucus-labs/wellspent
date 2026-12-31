"""Decide from the changed files whether a pull request could merge by itself.

Everything waits for the owner unless policy.json's `merge` section allows it, and the
strictest rule wins. File contents are untrusted: they're compared, never run.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

from factory.policy import Change, MergeRules, Policy, is_under

# Each file's mode and content hash, as `gate.files_at` returns them.
Files = dict[str, tuple[str, str]]

ORDINARY = "100644"
MAX_CHARACTERS = 100_000
MAX_LINES = 2_000

# HTML's own idea of a space, which is narrower than Python's.
SPACE = r"[ \t\r\n\f]"
VALUE = r"""(?:"[^"]*"|'[^']*'|[^ \t\r\n\f"'=<>`]+)"""
ATTRIBUTE = rf"{SPACE}++[\w:@#.$()\[\]-]++(?:{SPACE}*+={SPACE}*+{VALUE})?+"
TAG = rf"<[a-z][\w.-]*+(?:{ATTRIBUTE})*+{SPACE}*+/?>"
SCRIPT = rf"<script(?=[\s/>]).*?(?:</script(?={SPACE}|>)|\Z)"
STYLE = rf"<style(?=[\s/>])(.*?)(?:</style(?={SPACE}|>)|\Z)"
# What these hold is words to show, not tags.
WORDS_ONLY = (
    r"<(textarea|title|iframe|noscript|noembed|noframes|xmp|plaintext)(?=[\s/>])"
    r".*?(?:</\1|\Z)"
)
FLAGS = re.IGNORECASE | re.DOTALL | re.ASCII
# The parts of a component, in order. Classes are only read from its tags, and a tag
# that isn't written plainly ends the search.
PARTS = re.compile(
    rf"<!--.*?(?:-->|\Z)|{{{{.*?(?:}}}}|\Z)|{WORDS_ONLY}|{SCRIPT}|{STYLE}"
    rf"|(?P<tag>{TAG})|<[a-z].*",
    FLAGS,
)
ATTRIBUTES = re.compile(ATTRIBUTE, FLAGS)
PLAIN_CLASS = re.compile(rf"""{SPACE}+class="[^"'`<{{}}]*\"""")
SCRIPTS = re.compile(SCRIPT, FLAGS)
STYLES = re.compile(STYLE, FLAGS)
PLAIN_STYLE = {"", " scoped"}

AT_RULE = re.compile(r"@([^\s;{}(\"'/@]*)([^;{}]*[^\n]*)")
# These at-rules only group or describe styles. Any other one has to stay the same.
GROUPING = {"media", "supports", "layer", "apply", "theme", "keyframes"}
REFERENCE = re.compile(
    r"\b(?:url|src|image|image-set|cross-fade|element)\(|\bcomposes\b|:import\b|\\",
    re.IGNORECASE,
)

QUOTED = re.compile(r""""[^"]*"|'[^']*'""")
# An amount can also be a value that the page fills in: "${{ total }}" or "{{ total }} $".
# So can a sign on its own in quotes, as in "'$' + total".
MONEY = re.compile(
    r"[$€£¥]\s?(?:[0-9]|\{\{|\$\{)"
    r"|(?:[0-9]|\}\}|\$\{[^{}]*\})\s?[$€£¥](?!\{)"
    r"|[\"'`][A-Za-z ]{0,5}[$€£¥]\s?[\"'`]|[$€£¥]\s?[\"'`]\s*\+"
)
TEST_FILE = re.compile(r"\.(?:test|spec)(?:\.\w+)?[?#\"'`]|\bimport\.meta\.glob\b")
REACHES_OUT = re.compile(
    r"v-html|(?:inner|outer)HTML|insertAdjacentHTML|srcdoc|\bfetch\b|XMLHttpRequest"
    r"|sendBeacon|WebSocket|EventSource|\beval\b|\bFunction\(|cookie|localStorage"
    r"|sessionStorage|csrf|\bimport\s*\(|javascript:|https?:|[\"'`]//"
    # This app's own ways to send a request, which come from its modules.
    r"|\b(?:apiRequest|getJson|use(?:Auth|Admin)Controller)\b|/modules/",
    re.IGNORECASE,
)
IMPORT = re.compile(
    r"""import [\w$*{}, ]+ from (?:'[^'\\]+'|"[^"\\]+");?"""
    r"|(?:from [\w.]+ )?import [\w., ]+"
)
# These count as code, such as `it.only(` or `skip: true`, but not as words in a title.
TEST_SETUP = re.compile(
    r"[.@\[][\"'`]?(?:skip\w*|runIf|only|todo|fails|xfail|(?:use)?fixtures?)\b"
    r"|\b(?:skip\w*|only|todo|fails|xfail|fixture)[\"'`]?\s*[:(]"
    r"|\b(?:importorskip|expectedFailure|pytestmark|__test__|setConfig"
    r"|(?:before|after|around)(?:Each|All)|def\s+(?:set_?up|tear_?down)\w*)\b"
    r"|\.(?:do|un)?mock\w*|\bmock\w*\s*[.(]|\b\w*Mock\s*\("
    r"|\b(?:mocks|stubs)[\"'`]?\s*:"
    r"|\b(?:spyOn|stubGlobal|stubEnv|useFakeTimers|monkeypatch|vi\.fn)\b"
    r"|(?<!\.)\bpatch(?:\.\w+)*\s*\(|\bx(?:it|test|describe)\b",
    re.IGNORECASE,
)


def _outside_scripts(text: str) -> str:
    """Leave out a component's scripts, but nothing that could hold styles."""

    def kept(script: re.Match[str]) -> str:
        return script[0] if re.search("<(?:style|template)", script[0], FLAGS) else ""

    return SCRIPTS.sub(kept, text)


def _rules_that_refer(styles: str) -> list[str]:
    return [
        f"@{name}{rest}".strip()
        for name, rest in AT_RULE.findall(styles)
        if name.lower() not in GROUPING or "@" in rest
    ]


def style_references_changed(path: str, before: str, after: str) -> bool:
    """Return whether styles changed what they refer to outside themselves.

    Any change counts in a file whose styles use images or escapes.
    """
    if not path.endswith((".css", ".vue")):
        return False
    found = []
    for text in (before, after):
        blocks = [text]
        if path.endswith(".vue"):
            text = _outside_scripts(text)
            blocks = STYLES.findall(text)
        if REFERENCE.search(text):
            return True
        rules = []
        for block in blocks:
            if path.endswith(".vue"):
                opening, _, styles = block.partition(">")
                rules += [] if opening in PLAIN_STYLE else [block]
                block = styles
            rules += _rules_that_refer(block)
        found.append(rules)
    return found[0] != found[1]


def without_classes(text: str) -> str:
    """Leave out each tag's plain `class`."""

    def plain(part: re.Match[str]) -> str:
        if part["tag"] is None:
            return part[0]
        return ATTRIBUTES.sub(
            lambda item: "" if PLAIN_CLASS.fullmatch(item[0]) else item[0], part[0]
        )

    return PARTS.sub(plain, text)


def added_tests_problem(before: str, after: str, anywhere: bool = False) -> str | None:
    """Return why a test file gained more than imports, and tests at its end.

    With `anywhere`, tests can change anywhere in the file, but new tests still can't skip,
    mock or share setup.
    """
    if anywhere:
        _, added, _ = changed_lines(before, after)
        return (
            "new tests that skip, mock or share setup"
            if TEST_SETUP.search("\n".join(added))
            else None
        )
    more = "a test file with more than new tests at its end"
    new = after.split("\n")
    old = before.rstrip("\n").split("\n")
    imports = []
    position = 0
    for line in old:
        while position < len(new) and new[position] != line:
            if not IMPORT.fullmatch(new[position]):
                return more
            imports.append(new[position])
            position += 1
        if position == len(new):
            return more
        position += 1
    if TEST_SETUP.search("\n".join(imports + new[position:])):
        return "new tests that skip, mock or share setup"
    return None


def changed_lines(before: str, after: str) -> tuple[list[str], list[str], list[str]]:
    """Return the lines removed, the lines added, and the kept lines others moved past.

    A line that moved counts as both removed and added. When two lines swap places, only
    one of them has to move, so the other is one that it moved past.

    This keeps the longest run of lines that both versions have in the same order. It's
    Hyyrö's method, whose time depends on how many lines there are, not on what they say.
    """
    old, new = before.split("\n"), after.split("\n")
    places: dict[str, int] = {}
    for index, line in enumerate(old):
        places[line] = places.get(line, 0) | 1 << index
    # After each new line, a 0 bit marks an old line that makes the kept run longer.
    every = (1 << len(old)) - 1
    rows = [every]
    for line in new:
        same = rows[-1] & places.get(line, 0)
        rows.append(((rows[-1] + same) | (rows[-1] - same)) & every)

    removed: list[str] = []
    added: list[str] = []
    kept: list[str] = []
    # For each of those lines, how many kept lines come after it.
    removed_at: dict[str, list[int]] = {}
    added_at: dict[str, list[int]] = {}
    i, j = len(old), len(new)
    while i or j:
        if i and rows[j] >> (i - 1) & 1:
            i -= 1
            removed.append(old[i])
            removed_at.setdefault(" ".join(old[i].split()), []).append(len(kept))
        elif i and rows[j - 1] >> (i - 1) & 1:
            i, j = i - 1, j - 1
            kept.append(old[i])
        else:
            j -= 1
            added.append(new[j])
            added_at.setdefault(" ".join(new[j].split()), []).append(len(kept))

    passed: set[int] = set()
    for text in (removed_at.keys() & added_at.keys()) - {""}:
        there, here = removed_at[text], added_at[text]
        passed.update(range(min(there), max(here)), range(min(here), max(there)))
    return removed[::-1], added[::-1], [kept[place] for place in sorted(passed)[::-1]]


def _forms(word: str) -> str:
    """Match a word with its usual endings, like tax and taxes, or save and saving."""
    if word.endswith("e"):
        return rf"{re.escape(word[:-1])}(?:e[sdr]?|ing)"
    if word.endswith("y"):
        return rf"{re.escape(word[:-1])}(?:y|ys|ies|ied|ying)"
    return rf"{re.escape(word)}(?:s|es|ed|er|ing)?"


def words_in(lines: list[str], words: list[str]) -> set[str]:
    """Return which of the words some lines use, including inside a longer name."""
    # Read "totalDebt", "TFSARoom" and "total_debt" as two words each, and "RRSPs" as
    # one.
    split = r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])(?![A-Z]s(?![a-z]))|_"
    text = re.sub(split, " ", "\n".join(lines))
    either = "|".join(_forms(word) for word in words)
    found = re.findall(rf"(?<![a-z])(?:{either})(?![a-z])", text, re.IGNORECASE)
    return {word.lower() for word in found}


@dataclass
class FileCheck:
    """Compares the files before and after, reading the ones a rule asks about."""

    policy: Policy
    rules: MergeRules
    before: Files
    after: Files
    # Returns a file's text from its content hash.
    read: Callable[[str], str]
    # The feature folders of a story that its feature allows to merge by itself.
    own: tuple[str, ...] = ()

    def reasons(self, change: Change) -> list[str]:
        """Return why this file's change waits for the owner, if it does."""
        path = change.path
        if areas := self.policy.areas_for({path}):
            return [f"in a sensitive area ({areas[0]['name']})"]
        if self.policy.tier_of(change) > 1:
            return ["guarded"]
        if self.rules.wait.match(path):
            return ["always the owner's to merge"]
        if change.status == "removed":
            return ["deleted or moved"]
        versions = [files[path] for files in (self.before, self.after) if path in files]
        if {mode for mode, _ in versions} != {ORDINARY}:
            return ["not an ordinary file"]
        folder = self.rules.folder_that_must_exist(path)
        if folder and not any(is_under(item, folder) for item in self.before):
            return ["in a new feature folder"]
        styling_only = bool(self.rules.styling_only.match(path))
        if not styling_only and not self.rules.allowed.match(path):
            return ["not on the list of what can merge by itself"]
        if not path.endswith((".vue", ".js", ".css", ".py")):
            return []
        try:
            old = self.read(self.before[path][1]) if path in self.before else None
            new = self.read(self.after[path][1])
        except UnicodeDecodeError:
            return ["not plain text"]
        texts = (old or "", new)
        if any(len(t) > MAX_CHARACTERS or t.count("\n") > MAX_LINES for t in texts):
            return ["too large to compare"]
        own = any(is_under(path, folder) for folder in self.own)
        reasons = self._text_reasons(path, old, new, own)
        if styling_only and (
            old is None or without_classes(old) != without_classes(new)
        ):
            reasons.insert(0, "shared, and more than its styling changed")
        return reasons

    def _text_reasons(
        self, path: str, old: str | None, new: str, own: bool = False
    ) -> list[str]:
        if style_references_changed(path, old or "", new):
            return ["changing what a style refers to"]
        if self.policy.is_test(path):
            problem = None if old is None else added_tests_problem(old, new, own)
            return [problem] if problem else []
        versions = (old or "", new)
        if path.endswith(".vue"):
            versions = (without_classes(versions[0]), without_classes(new))
        removed, added, passed = changed_lines(*versions)
        if path.endswith(".css"):
            # Only quoted text can show up on a page.
            removed, added, passed = (
                [text for line in lines for text in QUOTED.findall(line)]
                for lines in (removed, added, passed)
            )
        words = self.rules.words
        touched = removed + added + passed
        amounts = {"an amount"} if any(map(MONEY.search, touched)) else set()
        # Reference examples and CI guard a story's own feature, not a reader.
        found = {
            "changing words about money": set()
            if own
            else words_in(touched, words["money"]) | amounts,
            "changing words about deleting": set()
            if own
            else words_in(touched, words["deleting"]),
            "adding something required": words_in(added, ["required"]),
            "using a test file": {
                "test or spec" for line in added if TEST_FILE.search(line)
            },
            "inserting HTML, or reaching outside the page": {
                re.sub(r"[^\w-]+", "", match[0]) or "another site"
                for line in added
                for match in REACHES_OUT.finditer(line)
            },
        }
        return [
            f"{reason} ({', '.join(sorted(uses)[:5])})"
            for reason, uses in found.items()
            if uses
        ]


def file_problems(check: FileCheck, changes: list[Change]) -> dict[str, list[str]]:
    """Return the files that wait for the owner, grouped by the reason."""
    problems: dict[str, list[str]] = {}
    for change in changes:
        for reason in check.reasons(change):
            problems.setdefault(reason, []).append(change.path)
    return problems
