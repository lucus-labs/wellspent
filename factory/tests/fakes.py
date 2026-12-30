"""A stand-in for GitHub that answers requests in the shapes the real API uses."""

import re
from itertools import count
from typing import Any
from urllib.parse import parse_qs, urlsplit

from factory.github import GitHub, GitHubError

REPO = "lucus-labs/wellspent"
OWNER = "lucusc"
HEAD = "f5842bce316855fe153ab8bf5c26b38c8c03b6a3"
MAIN = "a" * 40
MERGE_BASE = "c" * 40
EVENT_IDS = count(1)


def user(login: str) -> dict[str, Any]:
    return {"login": login, "type": "User"}


def changed(path: str, status: str = "modified", old: str | None = None) -> Any:
    item = {"filename": path, "status": status, "sha": "0" * 40, "changes": 1}
    return item | ({"previous_filename": old} if old else {})


def rendered(body: str | None) -> str:
    """Turn simple Markdown into the HTML GitHub makes from it."""
    parts = []
    lines = (body or "").replace("\r\n", "\n")
    for block in re.split(r"\n{2,}", lines):
        text = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", block.strip("\n"))
        text = re.sub(
            r"(?<!\w)#(\d+)",
            rf'<a href="https://github.com/{REPO}/issues/\1">#\1</a>',
            text,
        )
        if text.startswith("### "):
            parts.append(f'<h3 dir="auto">{text[4:]}</h3>')
        elif text.startswith("- "):
            items = "\n".join(f"<li>{line[2:]}</li>" for line in text.split("\n"))
            parts.append(f'<ul dir="auto">\n{items}\n</ul>')
        elif text:
            text = text.replace("\n", "<br>\n")
            parts.append(f'<p dir="auto">{text}</p>')
    return "\n".join(parts)


def person(name: str = "Lucus") -> dict[str, str]:
    return {"name": name, "email": "lucus@example.invalid"}


class FakeGitHub(GitHub):
    def __init__(self) -> None:
        super().__init__("test-token", REPO, "https://api.invalid")
        self.pulls: dict[int, dict[str, Any]] = {}
        self.files: dict[int, list[Any]] = {}
        self.issues: dict[int, dict[str, Any]] = {}
        self.events: dict[int, list[Any]] = {}
        self.comments: dict[int, list[Any]] = {}
        self.edited: dict[int | str, str | None] = {}
        self.sub_issues: dict[int, list[Any]] = {}
        self.blocked_by: dict[int, list[Any]] = {}
        # What GitHub says merging each pull request closes, like "owner/repo#50".
        self.closes: dict[int, list[str]] = {}
        self.commits = ["Do the work"]
        self.parents: dict[str, list[str]] = {}
        # Exact files for a commit, like {"docs/guide.md": "1" * 40}.
        self.trees: dict[str, dict[str, str]] = {}
        # Branches other than main, and the commit each one points to.
        self.branches: dict[str, str] = {}
        self.author = person()
        self.unlisted = 0
        self.runs: list[dict[str, Any]] = []
        # The jobs of each CI run, by run id.
        self.jobs: dict[int, list[dict[str, Any]]] = {}
        self.unchanged = ["README.md"]
        self.truncated: str | None = None
        self.compared = ""
        self.failing: str | None = None
        self.sent: list[tuple[str, str]] = []
        # Newest-first commits on main, and each pull request's commits, oldest first.
        self.main_commits: list[dict[str, Any]] = []
        self.pull_commits: dict[int, list[dict[str, Any]]] = {}

    def add_pull(self, number: int, files: list[Any], **changes: Any) -> dict[str, Any]:
        pull = {
            "number": number,
            "state": "open",
            "draft": False,
            "title": "Do the work",
            "body": "",
            "user": user(OWNER),
            "head": {"sha": HEAD, "ref": "work", "repo": {"full_name": REPO}},
            "base": {"ref": "main", "repo": {"full_name": REPO}},
        } | changes
        self.pulls[number] = pull
        self.files[number] = files
        return pull

    def add_issue(self, number: int, *labels: str, **changes: Any) -> dict[str, Any]:
        issue = {
            "id": number + 1000,
            "number": number,
            "state": "open",
            "state_reason": None,
            "title": "An issue",
            "body": "",
            "user": user(OWNER),
            "labels": [{"name": label} for label in labels],
            "assignees": [],
            "locked": False,
        } | changes
        self.issues[number] = issue
        self.events[number] = [
            self.event("labeled", "2026-12-27T04:49:45Z", label=label)
            for label in labels
        ]
        if issue["locked"]:
            self.events[number].append(self.event("locked", "2026-12-27T04:50:00Z"))
        return issue

    @staticmethod
    def event(
        name: str, created_at: str, label: str | None = None, actor: str = OWNER
    ) -> dict[str, Any]:
        return {
            "id": next(EVENT_IDS),
            "event": name,
            "actor": user(actor),
            "created_at": created_at,
            "label": {"name": label} if label else None,
        }

    def add_comment(self, number: int, body: str, **changes: Any) -> None:
        self.comments.setdefault(number, []).append(
            {
                "node_id": f"comment-{number}",
                "body": body,
                "user": user(OWNER),
                "created_at": "2026-12-27T06:00:00Z",
                "updated_at": "2026-12-27T06:00:00Z",
            }
            | changes
        )

    def request(self, method: str, path: str, body: Any = None) -> Any:
        self.sent.append((method, path))
        if self.failing and self.failing in path:
            raise GitHubError(f"{method} {path} returned 502.")
        if path == "/graphql":
            if comment := body["variables"].get("id"):
                return {"data": {"node": {"lastEditedAt": self.edited.get(comment)}}}
            number = body["variables"]["number"]
            if "closingIssuesReferences" in body["query"]:
                return self._closing(self.closes.get(number, []))
            if "parent" in body["query"]:
                if number in self.pulls:  # GitHub: "Could not resolve to an Issue"
                    return {"errors": [{"message": "Could not resolve to an Issue"}]}
                parent = self._parent(number)
                return {"data": {"repository": {"issue": {"parent": parent}}}}
            edited = self.edited.get(number)
            return {"data": {"repository": {"issue": {"lastEditedAt": edited}}}}

        url = urlsplit(path.removeprefix(f"/repos/{REPO}"))
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        if method == "POST":
            return None
        if found := re.fullmatch(r"/actions/runs/(\d+)/jobs", url.path):
            jobs = self.jobs.get(int(found[1]), [])
            return {"total_count": len(jobs), "jobs": jobs}
        if url.path.endswith("/runs"):
            runs = [run for run in self.runs if run["head_sha"] == query["head_sha"]]
            return {"total_count": len(runs), "workflow_runs": runs}

        if url.path == "/git/ref/heads/main":
            return {"ref": "refs/heads/main", "object": {"sha": MAIN}}
        if url.path.startswith("/git/matching-refs/heads/"):
            start = url.path.removeprefix("/git/matching-refs/heads/")
            # GitHub sends the whole list, whatever page is asked for.
            return [
                {"ref": f"refs/heads/{name}", "object": {"sha": sha, "type": "commit"}}
                for name, sha in self.branches.items()
                if name.startswith(start)
            ]
        if url.path.startswith("/compare/"):
            main, self.compared = url.path.removeprefix("/compare/").split("...")
            assert main == MAIN
            people = {"author": self.author, "committer": person()}
            commits = [{"commit": people | {"message": t}} for t in self.commits]
            return {
                "merge_base_commit": {"sha": MERGE_BASE},
                "files": [],
                "total_commits": len(commits) + self.unlisted,
                "commits": self._page(commits, {"page": "1"} | query),
            }
        if url.path.startswith("/git/commits/"):
            sha = url.path.removeprefix("/git/commits/")
            return {"sha": sha, "parents": [{"sha": p} for p in self.parents[sha]]}
        if url.path.startswith("/git/trees/"):
            assert query == {"recursive": "1"}
            return self._tree(url.path.removeprefix("/git/trees/"))

        if url.path == "/commits":
            return self._page(self.main_commits, {"page": "1"} | query)
        if found := re.fullmatch(r"/pulls/(\d+)/commits", url.path):
            return self._page(self.pull_commits.get(int(found[1]), []), query)

        if url.path == "/pulls":
            return self._page(self.pulls.values(), query)
        if url.path == "/issues":
            matching = filter(self._matches(query), self.issues.values())
            return [self.shown(issue) for issue in self._page(matching, query)]
        found = re.fullmatch(
            r"/(pulls|issues)/(\d+)(?:/(?:dependencies/)?(\w+))?", url.path
        )
        assert found, path
        kind, number, detail = found[1], int(found[2]), found[3]
        if detail:
            source = getattr(self, detail)
            return self._page(source.get(number, []), query)
        source = getattr(self, kind)
        if number not in source:
            raise GitHubError(f"{method} {path} returned 404.")
        waits_for = {"total_blocked_by": len(self.blocked_by.get(number, []))}
        return {"issue_dependencies_summary": waits_for} | self.shown(source[number])

    def _parent(self, number: int) -> dict[str, Any] | None:
        for parent, children in self.sub_issues.items():
            if number + 1000 in {child["id"] for child in children}:
                issue = self.issues.get(parent) or {"title": "", "labels": []}
                labels = issue["labels"]
                found = {"totalCount": len(labels), "nodes": labels}
                return {"number": parent, "title": issue["title"], "labels": found}
        return None

    def shown(self, issue: dict[str, Any]) -> dict[str, Any]:
        return {
            "html_url": f"https://github.com/{REPO}/issues/{issue['number']}",
            "body_html": rendered(issue["body"]),
        } | issue

    @staticmethod
    def _closing(issues: list[str]) -> dict[str, Any]:
        nodes = [
            {"number": int(number), "repository": {"nameWithOwner": repo}}
            for repo, number in (issue.split("#") for issue in issues)
        ]
        found = {"totalCount": len(nodes), "nodes": nodes}
        pull = {"closingIssuesReferences": found}
        return {"data": {"repository": {"pullRequest": pull}}}

    def _tree(self, commit: str) -> dict[str, Any]:
        """List the files before or after the change to the commit just compared."""
        assert commit in (MERGE_BASE, self.compared, *self.trees)
        after = commit != MERGE_BASE
        paths = {path: ("100644", "0" * 40) for path in self.unchanged}
        for number, pull in self.pulls.items():
            if pull["head"]["sha"] != self.compared:
                continue
            for item in self.files[number]:
                status, path = item["status"], item["filename"]
                if not after:
                    path = item.get("previous_filename", path)
                if status != ("removed" if after else "added"):
                    changed_now = after and status == "modified"
                    mode = item.get("mode", "100644") if after else "100644"
                    paths[path] = (mode, ("1" if changed_now else "0") * 40)
        if commit in self.trees:
            paths = {p: ("100644", sha) for p, sha in self.trees[commit].items()}
        kinds = {"160000": "commit"}  # A submodule.
        folders = {path.rsplit("/", 1)[0] for path in paths if "/" in path}
        return {
            "sha": commit,
            "truncated": commit == self.truncated,
            "tree": [
                {"path": path, "mode": "040000", "type": "tree", "sha": commit}
                for path in sorted(folders)
            ]
            + [
                {
                    "path": path,
                    "mode": mode,
                    "type": kinds.get(mode, "blob"),
                    "sha": sha,
                }
                for path, (mode, sha) in paths.items()
            ],
        }

    @staticmethod
    def _matches(query: dict[str, str]) -> Any:
        def matches(issue: dict[str, Any]) -> bool:
            names = {label["name"] for label in issue["labels"]}
            return (
                query["state"] in ("all", issue["state"])
                and ("labels" not in query or query["labels"] in names)
                and ("assignee" not in query or bool(issue["assignees"]))
            )

        return matches

    @staticmethod
    def _page(items: Any, query: dict[str, str]) -> list[Any]:
        size, page = int(query["per_page"]), int(query["page"])
        return list(items)[size * (page - 1) : size * page]


class FakeApp(GitHub):
    """The App's view of GitHub, holding the checks it reports on one commit."""

    def __init__(self) -> None:
        super().__init__("app-token", REPO, "https://api.invalid")
        self.checks: list[dict[str, Any]] = []
        self.failing: str | None = None
        self.signed_out = False

    @property
    def counted(self) -> str | None:
        """What GitHub goes by: the newest check, or None while it's unfinished."""
        conclusion: str | None = self.checks[-1]["conclusion"]
        return conclusion

    def request(self, method: str, path: str, body: Any = None) -> Any:
        if method == self.failing:
            raise GitHubError(f"{method} {path} returned 502.")
        if method == "DELETE":
            self.signed_out = True
            return None
        if method == "POST":
            assert path == f"/repos/{REPO}/check-runs"
            self.checks.append({"id": len(self.checks), "conclusion": None} | body)
            return self.checks[-1]
        check = self.checks[int(path.rsplit("/", 1)[1])]
        # GitHub answers 200 but won't reopen a finished check.
        if not (check["conclusion"] and body["status"] == "in_progress"):
            check.update(body)
        return check
