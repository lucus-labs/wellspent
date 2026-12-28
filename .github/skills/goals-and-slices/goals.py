"""Check, file and label goals and slices. Previews unless run with --apply."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from factory.gate import plan_approval_problem, same_login
from factory.github import GitHub, GitHubError
from factory.policy import Policy, folders_in, is_plain_path, is_under

Issue = dict[str, Any]

GOAL, GUARDED = "factory:goal", "factory:guarded"
NEEDS_OWNER, READY = "factory:needs-owner", "factory:ready"
LABELS = {GOAL, GUARDED, NEEDS_OWNER, READY}

GOAL_HEADINGS = "Outcome, Done when, Folders, Not included, Ask me about"
# These two match the "Feature or task" issue form.
SLICE_HEADINGS = "User need, Acceptance criteria, Folders, UX review, Context"
UX_OPTIONS = (
    "Wording about money, Navigation, New required fields, "
    "Actions that delete or can't be undone, None of these"
)
DELIVERS = "After this merges, you can "
PREPARES = re.compile(r"^This only prepares for slice (\d+): \S", re.MULTILINE)
YES = "**Goal approved.** The owner said:"
NOT_FILED: Issue = {"number": 0, "id": 0, "labels": [], "locked": False}


class Stop(Exception):
    """Something isn't right, so nothing more may be changed."""


@dataclass
class Filing:
    """What an issue should look like once it's filed."""

    title: str
    body: str
    labels: set[str]
    goal: int | None = None
    after: list[Issue] = field(default_factory=list)
    yes: str | None = None


def stop_on(problems: list[str]) -> None:
    if problems:
        raise Stop("\n".join(["Fix these first:", *(f"- {item}" for item in problems)]))


# Drafts


def tidy(text: str | None) -> str:
    return (text or "").replace("\r\n", "\n").strip()


def read_draft(text: str) -> tuple[str, str, str]:
    """Split a draft into its title, its body and the slices expected for a goal."""
    title, _, rest = tidy(text).partition("\n")
    body, _, slices = rest.partition("\n## Slices\n")
    return title.removeprefix("# ").strip(), tidy(body), tidy(slices)


def one_line(text: str) -> str:
    return " ".join(text.split())


def sections(body: str | None) -> dict[str, str]:
    parts = re.split(r"^### (.+)$", tidy(body), flags=re.MULTILINE)
    return {
        name.strip(): text.strip()
        for name, text in zip(parts[1::2], parts[2::2], strict=True)
    }


def guarded(policy: Policy, paths: list[str]) -> list[str]:
    return [path for path in paths if policy.tier_of_folder(path) > 1]


def uncovered(policy: Policy, paths: list[str], goal_paths: list[str]) -> list[str]:
    """Return the paths that a goal should list but doesn't."""
    counted = guarded(policy, paths) if guarded(policy, goal_paths) else paths
    return [path for path in counted if not any(is_under(path, g) for g in goal_paths)]


def path_problems(policy: Policy, paths: list[str]) -> list[str]:
    return [
        f"`{path}` isn't a plain path from the repository root."
        if not is_plain_path(path)
        else f"`{path}` is Tier 3 or never allowed, so leave it out."
        for path in paths
        if not is_plain_path(path) or policy.tier_of_folder(path) > 2
    ]


def shape_problems(policy: Policy, title: str, body: str, headings: str) -> list[str]:
    parts = sections(body)
    problems = [f"{name} is empty." for name, text in parts.items() if not text]
    if not title or title.startswith("#"):
        problems.append("Start with a title, like `# Title`.")
    if ", ".join(parts) != headings or not body.startswith("### "):
        problems.append(f"Use exactly these ### headings, in order: {headings}.")
    if "<!--" in body:
        problems.append("Take out the hidden comments.")
    return problems + path_problems(policy, folders_in(body))


def goal_problems(policy: Policy, title: str, body: str, slices: str) -> list[str]:
    problems = shape_problems(policy, title, body, GOAL_HEADINGS)
    outcome = one_line(sections(body).get("Outcome", ""))
    if not re.fullmatch(r"You can ((?!\. ).)+\.", outcome):
        problems.append("Outcome must be one sentence that starts with `You can`.")
    if (words := len(body.split())) >= 200:
        problems.append(f"The goal has {words} words. Keep it under 200.")
    paths = folders_in(body)
    if guarded(policy, paths) not in ([], paths):
        problems.append("Folders mixes guarded and open paths. List only the guarded.")

    start, *items = re.split(r"^(\d+)\. ", slices, flags=re.MULTILINE)
    count = len(items) // 2
    if start.strip() or items[::2] != [str(n + 1) for n in range(count)]:
        problems.append("Number the items under `## Slices` 1, 2, 3 and so on.")
    if not 2 <= count <= 4:
        problems.append(f"A goal has two to four slices. This has {count}.")
    if sum(bool(PREPARES.match(text)) for text in items[1::2]) > 1:
        problems.append("Only one slice in a goal can just prepare for another.")

    used: list[str] = []
    for number, text in enumerate(items[1::2], 1):
        listed = re.findall(r"^\s+(- .+)$", text, re.MULTILINE)
        needs = folders_in("\n".join(["### Folders", *listed]))
        used += needs
        if prepares := PREPARES.match(text):
            if not number < int(prepares[1]) <= count:
                problems.append(f"Slice {number} must prepare for a later slice.")
        elif not one_line(text).startswith(DELIVERS):
            problems.append(f"Slice {number} must start with `{DELIVERS.strip()}`.")
        if not needs:
            problems.append(f"Slice {number} lists no paths.")
        problems += path_problems(policy, needs)
        problems += [
            f"Slice {number} needs `{path}`, which the goal's Folders doesn't cover."
            for path in uncovered(policy, needs, paths)
        ]
    return problems + [
        f"No slice uses `{path}`, so take it out of the goal's Folders."
        for path in paths
        if not any(is_under(item, path) for item in used)
    ]


def slice_problems(policy: Policy, title: str, body: str) -> list[str]:
    problems = shape_problems(policy, title, body, SLICE_HEADINGS)
    need = sections(body).get("User need", "")
    if DELIVERS not in one_line(need) and not PREPARES.search(need):
        problems.append(
            f"User need must say `{DELIVERS.strip()} ...`, or have a line that starts "
            "`This only prepares for slice 2: ...` with that slice's number."
        )
    options, chosen = UX_OPTIONS.split(", "), sections(body).get("UX review", "")
    picked = chosen.split(", ")
    if not set(picked) <= set(options) or (options[-1] in picked and len(picked) > 1):
        problems.append(
            f"UX review must be one or more of these, separated by commas: "
            f"{UX_OPTIONS}. The last one goes on its own."
        )
    return problems


# GitHub


def names(issue: Issue) -> set[str]:
    return {label["name"] for label in issue["labels"]}


def numbers_of(issues: list[Issue]) -> set[int]:
    return {issue["number"] for issue in issues}


def finished(issue: Issue) -> bool:
    return bool(issue["state"] == "closed" and issue["state_reason"] == "completed")


class Goals:
    def __init__(
        self, github: GitHub, policy: Policy, guide: str, *, apply: bool = False
    ) -> None:
        self.github, self.policy, self.apply = github, policy, apply
        self.ready_allowed = "goals-and-slices" in guide

    def change(self, says: str, method: str, path: str, body: Any = None) -> Any:
        """Make one change. Nothing else in this script sends any."""
        print(says if self.apply else f"Preview: {says}")
        if self.apply:
            path = f"/repos/{self.github.repo}{path}"
            return self.github.request(method, path, body)
        return None

    def require_labels(self, labels: set[str]) -> None:
        """Stop if a label is missing, because GitHub would create it."""
        if refused := labels - LABELS:
            raise Stop(f"This script can't add {', '.join(sorted(refused))}.")
        existing = {label["name"] for label in self.github.get_all("/labels")}
        if missing := labels - existing:
            raise Stop(f"Ask the owner to create {', '.join(sorted(missing))}.")

    def set_label(self, issue: Issue, label: str, wanted: bool) -> None:
        number = issue["number"]
        path = f"/issues/{number}/labels"
        if wanted and label not in names(issue):
            self.require_labels({label})
            self.change(f"#{number}: add {label}", "POST", path, {"labels": [label]})
        elif not wanted and label in names(issue):
            self.change(f"#{number}: remove {label}", "DELETE", f"{path}/{label}")

    def paused(self) -> bool:
        label = self.policy.labels["paused"]
        return bool(self.github.get_all(f"/issues?state=all&labels={label}"))

    def slices(self, goal: int) -> list[Issue]:
        return self.github.get_all(f"/issues/{goal}/sub_issues")

    def waits_for(self, number: int) -> list[Issue]:
        return self.github.get_all(f"/issues/{number}/dependencies/blocked_by")

    def approval_problem(self, goal: Issue) -> str | None:
        """Return why a goal isn't approved, or None if the owner's approval stands."""
        number, paths = goal["number"], folders_in(goal["body"])
        if not same_login(goal["user"], self.policy.owner) or GOAL not in names(goal):
            return f"#{number} isn't a goal the owner filed."
        if not paths or path_problems(self.policy, paths):
            return f"Goal #{number} has missing or unusable Folders."
        if guarded(self.policy, paths):
            return plan_approval_problem(self.github, self.policy, goal)
        if goal["state"] != "open":
            return f"Goal #{number} is closed."

        said = [
            comment["created_at"]
            for comment in self.github.get_all(f"/issues/{number}/comments")
            if comment["body"].startswith(YES)
            and same_login(comment["user"], self.policy.owner)
            and comment["created_at"] == comment["updated_at"]
            and self.github.comment_last_edited(comment["node_id"]) is None
        ]
        changed = [self.github.issue_last_edited(number) or ""] + [
            event["created_at"]
            for event in self.github.get_all(f"/issues/{number}/events")
            if event["event"] in ("renamed", "closed", "reopened")
        ]
        # Times are whole seconds, so a change in the same second counts as later.
        if max(said, default="") <= max(changed):
            return f"Goal #{number} has no yes from the owner since it last changed."
        return None

    def ready_problem(self, item: Issue, approval: str | None) -> str | None:
        """Return why a slice can't have factory:ready, or None if it can."""
        policy, paths = self.policy, folders_in(item["body"])
        if approval:
            return approval
        if not same_login(item["user"], policy.owner) or not item["locked"]:
            return "It isn't a locked issue the owner filed."
        if not paths or path_problems(policy, paths) or guarded(policy, paths):
            return "It isn't only in open folders."
        waiting = [s for s in self.waits_for(item["number"]) if not finished(s)]
        if waiting:
            return f"It waits for #{', #'.join(str(s['number']) for s in waiting)}."
        if NEEDS_OWNER in names(item):
            return "It has a question for the owner."
        if not self.ready_allowed:
            return "factory/README.md doesn't let this script add factory:ready yet."
        return None

    def file(self, new: Filing) -> None:
        """Create an issue, or finish the one an earlier run left incomplete."""
        if self.paused():
            raise Stop("The factory is paused.")
        self.require_labels(new.labels)
        item = None
        # GitHub lists pull requests here too.
        for issue in self.github.get_all("/issues?state=open"):
            if issue["title"] != new.title:
                continue
            same_title = f"#{issue['number']} has this title but"
            if "pull_request" in issue:
                raise Stop(f"{same_title} is a pull request.")
            if not same_login(issue["user"], self.policy.owner):
                raise Stop(f"{same_title} the owner didn't write it.")
            if tidy(issue["body"]) != new.body:
                raise Stop(f"{same_title} different text.")
            item = issue
        content = {"title": new.title, "body": new.body}
        item = item or self.change(f"file {new.title!r}", "POST", "/issues", content)
        item = item or NOT_FILED
        try:
            self.finish(item, new)
            if self.apply:
                self.read_back(item["number"], new)
        except (Stop, GitHubError) as error:
            raise Stop(
                f"#{item['number']} isn't finished. {error} "
                "Fix that, then run the same command again."
            ) from error

    def finish(self, item: Issue, new: Filing) -> None:
        """Add whatever a filed issue is still missing."""
        number = item["number"]
        path = f"/issues/{number}"
        if not item["locked"]:
            self.change(f"#{number}: lock", "PUT", f"{path}/lock")
        for label in sorted(new.labels):
            self.set_label(item, label, True)

        if new.goal and number not in numbers_of(self.slices(new.goal)):
            self.change(
                f"#{number}: link to #{new.goal}",
                "POST",
                f"/issues/{new.goal}/sub_issues",
                {"sub_issue_id": item["id"]},
            )

        # In a preview the issue doesn't exist yet, so there's nothing to look up.
        linked = numbers_of(self.waits_for(number)) if number else set()
        for blocker in new.after:
            if blocker["number"] not in linked:
                self.change(
                    f"#{number}: wait for #{blocker['number']}",
                    "POST",
                    f"{path}/dependencies/blocked_by",
                    {"issue_id": blocker["id"]},
                )

        if new.yes and (not number or self.approval_problem(self.github.get(path))):
            quoted = "\n".join(f"> {line}" for line in new.yes.strip().splitlines())
            self.change(
                f"#{number}: record the yes",
                "POST",
                f"{path}/comments",
                {"body": f"{YES}\n\n{quoted}"},
            )

    def read_back(self, number: int, new: Filing) -> None:
        """Stop if what GitHub saved isn't what was meant."""
        saved = self.github.get(f"/issues/{number}")
        wrong = []
        if saved["title"] != new.title or tidy(saved["body"]) != new.body:
            wrong.append("text")
        if not same_login(saved["user"], self.policy.owner):
            wrong.append("author")
        if not saved["locked"]:
            wrong.append("lock")
        if not new.labels <= names(saved):
            wrong.append("labels")
        if numbers_of(self.waits_for(number)) != numbers_of(new.after):
            wrong.append("slices it waits for")
        if new.goal and number not in numbers_of(self.slices(new.goal)):
            wrong.append("link to its goal")
        if wrong:
            raise Stop(f"What GitHub saved doesn't match: {', '.join(wrong)}.")

        # Linking a slice must not have cancelled the goal's approval.
        goal = self.github.get(f"/issues/{new.goal}") if new.goal else saved
        if (new.goal or new.yes) and (problem := self.approval_problem(goal)):
            raise Stop(problem)
        print(f"#{number}: read back, and it all matches")

    def file_goal(self, draft: str, yes: str | None = None) -> None:
        title, body, slices = read_draft(draft)
        stop_on(goal_problems(self.policy, title, body, slices))
        if guarded(self.policy, folders_in(body)):
            if yes:
                raise Stop("The owner approves this goal with a label, not --yes.")
            self.file(Filing(title, body, {GOAL, NEEDS_OWNER}))
        elif yes and yes.strip():
            self.file(Filing(title, body, {GOAL}, yes=yes))
        else:
            raise Stop("Show the owner this goal, then put their reply in --yes.")

    def file_slice(
        self, draft: str, goal: int, after: list[int] | None, *, ask: bool = False
    ) -> None:
        title, body, _ = read_draft(draft)
        stop_on(slice_problems(self.policy, title, body))
        parent = self.github.get(f"/issues/{goal}")
        if problem := self.approval_problem(parent):
            raise Stop(problem)
        paths = folders_in(body)
        others = [item for item in self.slices(goal) if item["title"] != title]
        chosen = set(after or []) - {0}
        problems = [
            f"Goal #{goal}'s Folders doesn't cover `{path}`. Ask the owner."
            for path in uncovered(self.policy, paths, folders_in(parent["body"]))
        ]
        if sum(item["state"] == "open" for item in others) >= 2:
            problems.append(f"Goal #{goal} already has two unfinished slices.")
        if not re.search(rf"#{goal}\b", sections(body)["Context"]):
            problems.append(f"Context must name the goal, #{goal}.")
        if others and after is None:
            problems.append("Say what this waits for with --after, or use --after 0.")
        if chosen - numbers_of(others):
            problems.append(f"--after can only name other slices of goal #{goal}.")
        stop_on(problems)
        labels = {GUARDED} if guarded(self.policy, paths) else set()
        labels |= {NEEDS_OWNER} if ask else set()
        blockers = [item for item in others if item["number"] in chosen]
        self.file(Filing(title, body, labels, goal, blockers))

    def started(self) -> set[int]:
        """Return the issues that an open pull request in this repository closes."""
        closes = re.compile(
            r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+"
            rf"(?:{re.escape(self.github.repo)})?#(\d+)\b",
            re.IGNORECASE,
        )
        return {
            int(number)
            for pull in self.github.get_all("/pulls?state=open")
            if pull["head"]["repo"]
            and pull["head"]["repo"]["full_name"] == self.github.repo
            for number in closes.findall(pull["body"] or "")
        }

    def sync(self, *, remove_only: bool = False) -> None:
        """Take factory:ready off each slice that lost it, then add it where it's due."""
        if not remove_only and self.paused():
            print("The factory is paused, so this only removes.")
            remove_only = True
        started = self.started()
        goals: list[tuple[Issue, bool]] = []
        ready: list[Issue] = []
        for goal in self.github.get_all(f"/issues?state=all&labels={GOAL}"):
            approval = self.approval_problem(goal)
            goals.append((goal, goal["state"] == "open" and approval is not None))
            for item in self.slices(goal["number"]):
                if item["state"] != "open":
                    continue
                if item["assignees"] or item["number"] in started:
                    print(f"#{item['number']}: started, so its label stays as it is")
                elif problem := self.ready_problem(item, approval):
                    print(f"#{item['number']}: not ready. {problem}")
                    self.set_label(item, READY, False)
                else:
                    ready.append(item)
        if remove_only:
            return
        for goal, waiting in goals:
            self.set_label(goal, NEEDS_OWNER, waiting)
        for item in ready:
            self.set_label(item, READY, True)
        if ready and self.apply:
            # Something may have changed while this was running.
            self.sync(remove_only=True)


def read_arguments(arguments: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "file"):
        kinds = commands.add_parser(command).add_subparsers(dest="kind", required=True)
        goal, item = kinds.add_parser("goal"), kinds.add_parser("slice")
        goal.add_argument("draft", type=Path)
        item.add_argument("draft", type=Path)
        if command == "file":
            goal.add_argument("--yes", help="the owner's own words")
            goal.add_argument("--apply", action="store_true")
            item.add_argument("--goal", type=int, required=True)
            item.add_argument("--after", type=int, nargs="+", metavar="SLICE")
            item.add_argument("--ask", action="store_true", help="it has a question")
            item.add_argument("--apply", action="store_true")
    sync = commands.add_parser("sync")
    sync.add_argument("--remove-only", action="store_true")
    sync.add_argument("--apply", action="store_true")
    return parser.parse_args(arguments)


def run(args: argparse.Namespace) -> None:
    policy = Policy.load()
    draft = "" if args.command == "sync" else args.draft.read_text(encoding="utf-8")
    if args.command == "check":
        title, body, slices = read_draft(draft)
        if args.kind == "goal":
            stop_on(goal_problems(policy, title, body, slices))
        else:
            stop_on(slice_problems(policy, title, body))
        print("The draft passes. Now go through the checklist in SKILL.md.")
        return
    guide = (ROOT / "factory" / "README.md").read_text(encoding="utf-8")
    goals = Goals(GitHub.from_environment(), policy, guide, apply=args.apply)
    if args.command == "sync":
        goals.sync(remove_only=args.remove_only)
    elif args.kind == "goal":
        goals.file_goal(draft, args.yes)
    else:
        goals.file_slice(draft, args.goal, args.after, ask=args.ask)


def main(arguments: list[str] | None = None) -> int:
    try:
        run(read_arguments(arguments))
    except (Stop, GitHubError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
