"""Read what an approved design says, from the page GitHub showed the owner.

The Markdown behind an issue can say things the page doesn't show, so read the HTML
GitHub made from it. Anything unusual is refused rather than worked out.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from factory.github import GitHubError
from factory.policy import is_plain_path

HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
NO_END = {"br", "hr", "img", "input"}
LISTS = {"p", "br", "ul", "ol", "li", "code"}
# A path, and optionally "/" or "/**" for everything in it. "/*" is refused because it
# could mean only the files directly inside.
FOLDER = re.compile(r"([\w.@/-]*[\w.@-])(?:/|/\*\*)?", re.ASCII)


class Unclear(Exception):
    """The text doesn't plainly say what the gate needs to know."""


@dataclass
class Section:
    """A top-level heading and everything under it."""

    tag: str
    name: str = ""
    plain: bool = True
    text: str = ""
    tags: set[str] = field(default_factory=set)
    nested: bool = False
    links: list[str] = field(default_factory=list)


class _Page(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.sections: list[Section] = []
        self.headings: list[str] = []
        self._open: list[str] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in HEADINGS:
            self.headings.append("")
        if tag in ("h1", "h2", "h3") and not self._open:
            self.sections.append(Section(tag))
        elif self._in_title():
            # A crossed-out heading, for example, doesn't mean what it says.
            self.sections[-1].plain = False
        elif self.sections:
            section = self.sections[-1]
            section.tags.add(tag)
            kind = {"ul", "ol"} if tag in ("ul", "ol") else {tag}
            # GitHub hides a line break inside code.
            section.nested |= bool((kind | {"code"}) & set(self._open))
            section.links += [dict(attrs).get("href") or ""] if tag == "a" else []
            if tag in LISTS - {"code"}:
                section.text += "\n"
        if tag not in NO_END:
            self._open.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self._open:
            while self._open.pop() != tag:
                pass
        if tag in LISTS - {"code"} and self.sections:
            self.sections[-1].text += "\n"

    def handle_data(self, data: str) -> None:
        # Pages show these as spaces. Only tags start a new line.
        data = re.sub(r"[\r\n]", " ", data)
        if HEADINGS & set(self._open):
            self.headings[-1] += data
        if self._in_title():
            self.sections[-1].name += data
        elif self.sections:
            self.sections[-1].text += data

    def _in_title(self) -> bool:
        return bool(
            self.sections and self._open and self._open[0] == self.sections[-1].tag
        )


def _letters(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return "".join(character for character in text if character.isalpha())


def _section(issue: dict[str, Any], name: str) -> Section:
    """Return the one section with this name, if nothing else could pass for it."""
    if not {"body_html", "html_url"} <= issue.keys():
        raise GitHubError(f"GitHub didn't return the text of #{issue['number']}.")
    page = _Page(issue["body_html"] or "")
    if any(
        character.isalpha() and not character.isascii()
        for heading in page.headings
        for character in heading
    ):
        raise Unclear("has a heading with letters outside plain A to Z")
    alike = [text for text in page.headings if _letters(text) == name.lower()]
    found = [
        item
        for item in page.sections
        if item.tag == "h3" and item.plain and item.name.strip() == name
    ]
    if len(alike) != 1 or len(found) != 1:
        raise Unclear(f"needs exactly one `### {name}` heading, on its own line")
    return found[0]


def feature_of(design: dict[str, Any]) -> int | None:
    """Return the feature a design is for, or None if it says it has none."""
    section = _section(design, "Feature")
    text = section.text.strip()
    if number := re.fullmatch(r"#([1-9][0-9]{0,8})", text):
        issues = design["html_url"].rsplit("/", 1)[0]
        if section.tags <= {"p", "a"} and section.links == [f"{issues}/{number[1]}"]:
            return int(number[1])
    elif re.match(r"None:\s*\w", text) and section.tags <= LISTS | {
        "a",
        "em",
        "strong",
    }:
        return None
    raise Unclear(
        "must have either a feature's number, like `#12`, or `None:` and a reason "
        "under `### Feature`"
    )


def folders_of(design: dict[str, Any]) -> list[str]:
    """Return the folders a design lists.

    The owner must be able to see each one, so only a simple list counts. A code block
    scrolls sideways, tags inside each other shrink or move text, and a gap hides it.
    """
    section = _section(design, "Folders")
    lines = [line.strip() for line in section.text.split("\n") if line.strip()]
    found = [FOLDER.fullmatch(line) for line in lines]
    folders = [match[1] for match in found if match]
    if not lines:
        raise Unclear("doesn't list any folders under `### Folders`")
    if (
        not section.tags <= LISTS
        or section.nested
        or re.search(r"\s{20}", section.text)
        or len(folders) != len(lines)
        or not all(map(is_plain_path, folders))
    ):
        raise Unclear(
            "has something under `### Folders` that isn't a plain path. Use a simple "
            "list with each path on its own line, in backticks if it has underscores"
        )
    return folders
