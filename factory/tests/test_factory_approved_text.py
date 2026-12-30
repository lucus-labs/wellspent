"""Reading a design, using HTML that GitHub made from each kind of Markdown."""

import io
import urllib.request
from typing import Any

import pytest

from factory.approved_text import Unclear, feature_of, folders_of
from factory.github import GitHub, GitHubError

ISSUES = "https://github.com/lucus-labs/wellspent/issues"
LINK = f'<a class="issue-link js-issue-link" href="{ISSUES}/53">#53</a>'
FEATURE = f'<h3 dir="auto">Feature</h3>\n<p dir="auto">{LINK}</p>\n'
FOLDERS = '<h3 dir="auto">Folders</h3>\n<p dir="auto">scripts</p>\n'
FENCE = '<pre class="notranslate"><code class="notranslate">'


def design(html: str | None) -> dict[str, Any]:
    return {"number": 12, "html_url": f"{ISSUES}/12", "body_html": html}


def feature_text(html: str) -> dict[str, Any]:
    return design(f'<h3 dir="auto">Feature</h3>\n{html}\n{FOLDERS}')


def folder_text(html: str) -> dict[str, Any]:
    return design(f'{FEATURE}<h3 dir="auto">Folders</h3>\n{html}')


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        (f'<p dir="auto">{LINK}</p>', 53),
        ('<p dir="auto">None: it\'s a small fix.</p>', None),
        (
            f"""<p dir="auto">None: a <code>sign-in</code> bug, see {LINK}.</p>
<ul dir="auto">
<li>It has <strong>no</strong> feature.</li>
</ul>""",
            None,
        ),
    ],
)
def test_a_design_names_its_feature_or_says_why_it_has_none(
    html: str, expected: int | None
) -> None:
    assert feature_of(feature_text(html)) == expected


@pytest.mark.parametrize(
    "html",
    [
        "",
        '<p dir="auto">#99999</p>',  # No such issue, so GitHub adds no link.
        '<p dir="auto"><a href="https://example.invalid" rel="nofollow">#53</a></p>',
        f'<p dir="auto"><a href="{ISSUES}/54">#53</a></p>',
        '<p dir="auto"><a href="https://github.com/cli/cli/issues/53">#53</a></p>',
        '<p dir="auto"><a href="https://github.com/lucus-labs/wellspent/pull/53">#53</a>',
        '<p dir="auto"><a href="https://github.com/cli/cli/pull/1">cli/cli#1</a></p>',
        f'<p dir="auto">{LINK} and {LINK}</p>',
        f'<p dir="auto">Part of {LINK}</p>',
        f'<p dir="auto">{LINK}</p>\n<p dir="auto">None: not really.</p>',
        f'<p dir="auto"><del>{LINK}</del></p>',
        '<p dir="auto">None</p>',
        '<p dir="auto">None:</p>',
        '<p dir="auto">None: .</p>',
        '<p dir="auto">No feature: a small fix.</p>',
        '<p dir="auto"><em>No response</em></p>',
        '<p dir="auto"><del>None: a small fix.</del></p>',
        f'<p dir="auto">None: a fix.</p>\n<h4 dir="auto">Really</h4>\n<p>{LINK}</p>',
    ],
)
def test_any_other_feature_text_fails(html: str) -> None:
    with pytest.raises(Unclear, match="either a feature's number"):
        feature_of(feature_text(html))


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        (
            """<p dir="auto">src/api/app/modules/auth<br>
deploy/**</p>
<ul dir="auto">
<li><code class="notranslate">scripts/x/</code></li>
</ul>
<h3 dir="auto">Tests</h3>
<p dir="auto">src/engine</p>""",
            ["src/api/app/modules/auth", "deploy", "scripts/x"],
        ),
        (
            '<p dir="auto"><code class="notranslate">src/a/__init__.py</code></p>',
            ["src/a/__init__.py"],
        ),
        (
            "<ul>\n<li>\n<p>src/a</p>\n</li>\n<li>\n<p>src/b</p>\n</li>\n</ul>",
            ["src/a", "src/b"],
        ),
        (
            '<p dir="auto">scripts</p>\n<h2 dir="auto">Next</h2>\n<div>Any</div>',
            ["scripts"],
        ),
    ],
)
def test_folders_are_read_as_shown(html: str, expected: list[str]) -> None:
    assert folders_of(folder_text(html)) == expected


@pytest.mark.parametrize(
    "html",
    [
        # Unprotected underscores and stars turn into bold, which loses them.
        '<p dir="auto">src/a/<strong>init</strong>.py</p>',
        '<p dir="auto">src/<strong>/x/</strong></p>',
        '<p dir="auto"><del>scripts</del></p>',
        '<p dir="auto"><a href="https://x.invalid/a">scripts</a></p>',
        '<p dir="auto"><img src="https://x.invalid/a" alt="src/engine">scripts</p>',
        '<p dir="auto">scripts<sup><a href="#fn-1">1</a></sup></p>',
        '<p dir="auto"><math-renderer>$scripts$</math-renderer></p>',
        '<ul><li><input type="checkbox" disabled=""> scripts</li></ul>',
        '<div dir="auto">scripts</div>',
        '<section data-type="mermaid"><div>scripts</div></section>',
        '<div class="highlight"><pre class="notranslate">scripts</pre></div>',
        f"{FENCE}docs\n{' ' * 500}scripts\n</code></pre>",
        '<pre lang="zzz" class="notranslate"><code>scripts\n</code></pre>',
        "<details><summary>More</summary>\nscripts</details>",
        '<p dir="auto">scripts</p>\n<h4 dir="auto">Except</h4>\n<p>scripts/x</p>',
        '<p dir="auto">Everything in scripts</p>',
        '<p dir="auto">nothing\nin\nscripts</p>',
        '<ul dir="auto">\n<li>all of\nscripts</li>\n</ul>',
        '<p dir="auto"><code>not\nscripts</code></p>',
        '<p dir="auto">not&#13;scripts</p>',
        '<p dir="auto">scripts/../src</p>',
        '<p dir="auto">src/*/x</p>',
        '<p dir="auto">**</p>',
        '<p dir="auto">src/*</p>',
        '<p dir="auto"><code>src/*</code></p>',
        '<p dir="auto">src/*/</p>',
        '<p dir="auto">src/* `</p>',
        '<p dir="auto">- src</p>',
        "<p><code>deploy<br>ment.md</code></p>",
        '<p dir="auto">scr\u200bipts</p>',
        '<p dir="auto">docs<br>\n\u3164</p>',
        f"<p>docs{'<br>' * 40}scripts</p>",
        f"<p>docs</p><p>{'&nbsp;' * 40}scripts</p>",
        "<p>docs<br><code><code>scripts</code></code></p>",
        "<ul><li>docs<ul><li>scripts</li></ul></li></ul>",
        "<ul><li>docs<ol><li>scripts</li></ol></li></ul>",
        "<ul><ol>scripts</ol></ul>",
        '<p dir="auto"><em>No response</em></p>',
    ],
)
def test_anything_but_plain_paths_fails(html: str) -> None:
    with pytest.raises(Unclear, match="isn't a plain path"):
        folders_of(folder_text(html))


def test_a_path_does_not_join_what_follows_its_paragraph() -> None:
    shown = '<p dir="auto">src/api</p>-old<ul>-new<li>a</li>b</ul>c<ol>d</ol>'
    folders = ["src/api", "-old", "-new", "a", "b", "c", "d"]
    assert folders_of(folder_text(shown)) == folders


def test_an_empty_list_of_folders_fails() -> None:
    with pytest.raises(Unclear, match="doesn't list any"):
        folders_of(folder_text('<h3 dir="auto">Tests</h3>\n<p>scripts</p>'))


@pytest.mark.parametrize(
    "html",
    [
        None,
        "",
        FEATURE,
        FOLDERS + FOLDERS,
        FOLDERS.replace("h3", "h2"),
        FOLDERS.replace("Folders", "folders"),
        FOLDERS.replace("Folders", "Folders:"),
        FOLDERS.replace("Folders", "<del>Folders</del>"),
        FOLDERS.replace("Folders", "Folders<img src='https://x.invalid/a'>"),
        FOLDERS + '<h2 dir="auto">Folders</h2>\n<p dir="auto">src/engine</p>',
        FOLDERS + '<h5 dir="auto"><em>FOLDERS</em>:</h5>\n<p dir="auto">src/engine</p>',
        FOLDERS + '<h3 dir="auto">Fol\u200bders</h3>\n<p dir="auto">src/engine</p>',
        FOLDERS + f"<blockquote>\n{FOLDERS}</blockquote>",
        FOLDERS + f"<details><summary>Details</summary>\n{FOLDERS}</details>",
        f"<details><summary>Details</summary>\n{FOLDERS}</details>",
        f"<blockquote>\n{FOLDERS}</blockquote>",
        '<ul dir="auto">\n<li>\n<h3 dir="auto">Folders</h3>\nscripts</li>\n</ul>',
        f"{FENCE}### Folders\n\nscripts\n</code></pre>",
        '<br>\n### Folders\n<p dir="auto">scripts</p>',
    ],
)
def test_there_must_be_one_plain_heading(html: str | None) -> None:
    with pytest.raises(Unclear, match="exactly one `### Folders` heading"):
        folders_of(design(html))


def test_a_heading_with_lookalike_letters_fails() -> None:
    lookalike = FOLDERS.replace("Folders", "F\u043elders")
    with pytest.raises(Unclear, match="outside plain A to Z"):
        folders_of(design(lookalike + FOLDERS))


def test_an_example_in_a_code_block_does_not_count() -> None:
    example = f"{FENCE}### Folders\n\nsrc/engine\n</code></pre>\n"
    assert folders_of(design(example + FOLDERS)) == ["scripts"]


@pytest.mark.parametrize("missing", ["body_html", "html_url"])
def test_a_missing_answer_fails(missing: str) -> None:
    issue = design(FEATURE + FOLDERS)
    del issue[missing]
    with pytest.raises(GitHubError):
        feature_of(issue)
    with pytest.raises(GitHubError):
        folders_of(issue)


def test_github_is_asked_for_the_html_of_issues_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str | None] = []

    def answer(request: urllib.request.Request, timeout: int) -> io.BytesIO:
        asked.append(request.get_header("Accept"))
        return io.BytesIO(b"{}")

    monkeypatch.setattr(urllib.request, "urlopen", answer)
    github = GitHub("token", "lucus-labs/wellspent", "https://api.invalid")
    github.get("/issues/12")
    github.get("/pulls/30")
    assert asked == ["application/vnd.github.full+json", "application/vnd.github+json"]
