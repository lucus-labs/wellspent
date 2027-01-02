"""Say which open pull requests could merge by themselves, and why the others wait.

This only reports. It has no code that merges, and its GitHub client refuses to write.
"""

import base64
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from factory.approved_text import Unclear, folders_of
from factory.cord import line_stop, missing_reports, revert_stop
from factory.gate import (
    BASE,
    NotApproved,
    Outcome,
    Report,
    approval,
    check,
    files_at,
    locked_story_folders,
    main_sha,
    quote_paths,
    safe,
)
from factory.github import GitHub, GitHubError
from factory.merge_evidence import NOTHING_PLANNED, ci_problem, qa_problem, ux_problem
from factory.merge_files import FileCheck, file_problems
from factory.policy import (
    FEATURE_ROOTS,
    MergeRules,
    Policy,
    SettingsError,
    feature_names,
    is_under,
    same_login,
)
from factory.stories import (
    closed_by_merging,
    feature_above,
    numbers_after,
    open_designs,
    planned_kind,
)

MENTION = re.compile(r"(?:#|\bGH-|/issues/)([0-9]{1,5})\b", re.IGNORECASE)
MAX_MENTIONS = 50
# The gate uses the same hourly allowance from GitHub, so a report leaves it this much.
KEEP_FOR_THE_GATE = 500
BASE_CHANGES = {"base_ref_changed", "automatic_base_change_succeeded"}


class ReadOnlyGitHub(GitHub):
    """A client that can only read, whatever its token allows."""

    def request(self, method: str, path: str, body: Any = None) -> Any:
        # Every GraphQL request is a POST, so go by what it asks for.
        query = body["query"] if (method, path) == ("POST", "/graphql") else ""
        asks = query.startswith("query(") and "mutation" not in query
        if method != "GET" and not asks:
            raise GitHubError(f"{method} {path} would write, and this only reads.")
        return super().request(method, path, body)

    def requests_left(self) -> int:
        """Return how many more requests GitHub allows this hour."""
        try:
            left = self.request("GET", "/rate_limit")["resources"]["core"]["remaining"]
            return int(left)
        except (LookupError, TypeError, ValueError) as error:
            raise GitHubError("Couldn't read how many requests are left.") from error

    def text_of(self, blob: str) -> str:
        """Return a file's text from its content hash."""
        content = self.get(f"/git/blobs/{blob}")
        if content["encoding"] != "base64":
            raise GitHubError(f"GitHub didn't send all of file {blob}.")
        return base64.b64decode(content["content"]).decode("utf-8")


@dataclass(frozen=True)
class Decision:
    """What would happen to one pull request, at one commit."""

    number: int
    commit: str
    outcome: Outcome | None = None
    waits: tuple[str, ...] = ()
    # The setting that isn't on yet for this kind of pull request.
    turned_off: str | None = None

    @property
    def merges(self) -> bool:
        return not self.waits and self.turned_off is None

    def __str__(self) -> str:
        if self.waits:
            return "would wait: " + "; ".join(self.waits)
        if self.turned_off:
            return f"would merge if `{self.turned_off}` were on"
        return "would merge"


def reused_commit_problem(github: GitHub, pull: dict[str, Any]) -> str | None:
    """Return why this commit isn't only this pull request's, going into main."""
    for other in github.get_all("/pulls?state=all"):
        if (
            other["number"] == pull["number"]
            or (other["head"]["repo"] or {}).get("full_name") != github.repo
        ):
            continue
        if other["head"]["sha"] == pull["head"]["sha"]:
            return "another pull request has the same commit"
        if other["head"]["ref"] == pull["head"]["ref"]:
            return "another pull request used the same branch"
    events = github.get_all(f"/issues/{pull['number']}/events")
    if any(event["event"] in BASE_CHANGES for event in events):
        return "the branch it merges into was changed"
    return None


def planned_work_problems(
    github: GitHub,
    policy: Policy,
    pull: dict[str, Any],
    commits: list[str],
    paths: list[str],
) -> list[str]:
    """Return any open planned work that this mentions, or that covers its files."""
    texts = (pull["head"]["ref"], pull["title"], pull["body"] or "", *commits)
    numbers = {int(n) for text in texts for n in MENTION.findall(text)}
    if len(numbers) > MAX_MENTIONS:
        return ["it mentions too many issues to check"]
    problems = []
    for number in sorted(numbers):
        try:
            issue = github.get(f"/issues/{number}")
        except GitHubError:
            problems.append(f"it mentions #{number}, which couldn't be read")
            continue
        if "pull_request" in issue or issue["state"] != "open":
            continue
        if kind := planned_kind(github, policy, issue):
            problems.append(f"it mentions {kind} #{number}, which is still open")

    for design in open_designs(github, policy):
        number = design["number"]
        try:
            folders = folders_of(design)
        except Unclear:
            problems.append(f"the folders of open design #{number} can't be read")
            continue
        features = feature_names([f"{folder}/" for folder in folders])
        if features & feature_names(paths) or any(
            is_under(path, folder) for path in paths for folder in folders
        ):
            problems.append(f"open design #{number} covers some of its files")
    return problems


def _file_waits(
    github: ReadOnlyGitHub,
    policy: Policy,
    rules: MergeRules,
    report: Report,
    merge_base: str,
    commit: str,
    own: tuple[str, ...] = (),
) -> list[str]:
    before, after = files_at(github, merge_base), files_at(github, commit)
    files = FileCheck(policy, rules, before, after, github.text_of, own)
    problems = file_problems(files, [change for _, change in report.files])
    return [f"{reason}: {quote_paths(paths, 5)}" for reason, paths in problems.items()]


def auto_merge_problem(
    github: GitHub, policy: Policy, pull: dict[str, Any]
) -> str | None:
    """Return why this story's feature hasn't switched on merging, or nothing.

    The feature needs both labels, each added by the owner, and no edit since. The
    owner may also show up as the organization, which is how the Actions token sees it.
    """
    designs = numbers_after("design:", pull["body"])
    if len(designs) != 1:
        return "its feature can't be found, because it doesn't name one design"
    try:
        number = feature_above(policy, github.get(f"/issues/{min(designs)}"))
        if number is None:
            return f"design #{min(designs)} doesn't name a feature"
        feature = github.get(f"/issues/{number}")
        if not same_login(feature["user"], policy.owner):
            return f"feature #{number} wasn't filed from @{policy.owner}'s account"
        for name in ("feature_approved", "auto_merge"):
            approval(
                github, policy, feature, "feature", policy.labels[name], or_org=True
            )
    except (Unclear, NotApproved) as error:
        return f"it has no feature that allows merging ({error})"
    return None


def own_feature_folders(
    github: GitHub, policy: Policy, pull: dict[str, Any]
) -> tuple[str, ...]:
    """Return the feature folders the story listed when it was locked.

    Only these get the lighter file rules. A folder counts only if its feature name
    is also named in the story's design or feature, so a story can't claim another
    feature's folder. Shared files and other features keep every rule.
    """
    try:
        design = min(numbers_after("design:", pull["body"]))
        feature = feature_above(policy, github.get(f"/issues/{design}"))
        texts = [github.get(f"/issues/{n}")["body"] or "" for n in (design, feature)]
        story = min(numbers_after("closes", pull["body"]))
    except (ValueError, TypeError, Unclear, GitHubError):
        return ()
    named = {
        name
        for text in texts
        for root in FEATURE_ROOTS
        for name in re.findall(re.escape(root) + r"([A-Za-z_][\w-]*)\b(?!\.)", text)
    }
    folders, problem = locked_story_folders(github, policy, story)
    if problem:
        return ()
    return tuple(
        folder.strip("/")
        for folder in folders
        for root in FEATURE_ROOTS
        if folder.startswith(root)
        and folder[len(root) :].strip("/").split("/")[0] in named
    )


def decide(
    github: ReadOnlyGitHub,
    policy: Policy,
    rules: MergeRules,
    number: int,
    wait: float = 5,
) -> Decision:
    """Decide about one pull request, using only what GitHub says now."""
    pull = github.get(f"/pulls/{number}")
    commit, branch = pull["head"]["sha"], pull["head"]["ref"]
    waits: list[str | None] = ["it's a draft" if pull["draft"] is not False else None]
    turned_off = None

    def decision() -> Decision:
        reasons = tuple(reason for reason in waits if reason)
        return Decision(number, commit, outcome, reasons, turned_off)

    # Run the gate's rules now, on what GitHub says now.
    report = check(github, policy, number, commit, wait)
    outcome = report.outcome
    if outcome is None:
        waits.append("the factory gate doesn't pass it yet")
        return decision()
    if outcome not in (Outcome.OPEN, Outcome.STORY, Outcome.OWNER_COMMIT):
        waits.append(f"the owner merges it ({outcome.value})")
        return decision()

    main = main_sha(github)
    compared = github.get(f"/compare/{main}...{commit}?per_page=1")
    merge_base = compared["merge_base_commit"]["sha"]
    commits = github.commit_texts(main, commit)
    waits += [
        reused_commit_problem(github, pull),
        ci_problem(github, policy, commit, branch, "pull_request"),
    ]
    if outcome is Outcome.OWNER_COMMIT:
        turned_off = None if rules.tier_3 else "tier_3"
        closes = closed_by_merging(github, pull, commits, wait)
        if closes:
            waits.append(f"merging it would close {len(closes)} issue(s)")
        return decision()

    paths = [change.path for _, change in report.files]
    switched = None
    own: tuple[str, ...] = ()
    if outcome is Outcome.STORY:
        switched = auto_merge_problem(github, policy, pull)
        if switched is None:
            own = own_feature_folders(github, policy, pull)
    waits += _file_waits(github, policy, rules, report, merge_base, commit, own)
    if outcome is Outcome.OPEN:
        builds = NOTHING_PLANNED
        waits += planned_work_problems(github, policy, pull, commits, paths)
    else:
        # The gate already checked that it closes exactly one story.
        builds = f"story #{min(numbers_after('closes', pull['body']))}"
        turned_off = None if rules.stories else "stories"
        waits.append(switched)
    waits += [
        ux_problem(pull["body"]),
        qa_problem(github, policy, number, commit, builds=builds, paths=paths),
    ]
    return decision()


def stop_reasons(github: GitHub, policy: Policy) -> list[str]:
    """Return what would stop everything from merging."""
    stops = []
    if why := line_stop(github, policy):
        stops.append(why)
    if why := revert_stop(github, policy):
        stops.append(why)
    if problem := ci_problem(github, policy, main_sha(github), BASE, "push"):
        stops.append(f"On the newest commit of `{BASE}`, {problem}.")
    return stops


def decide_all(
    github: ReadOnlyGitHub, policy: Policy, rules: MergeRules, wait: float = 5
) -> list[Decision]:
    """Decide about every open pull request: Tier 3 first, then the oldest."""
    decisions = []
    for pull in github.get_all("/pulls?state=open"):
        number = int(pull["number"])
        try:
            decisions.append(decide(github, policy, rules, number, wait))
        except (
            GitHubError,
            AttributeError,
            LookupError,
            TypeError,
            ValueError,
        ) as error:
            reason = f"the check couldn't finish ({safe(str(error)[:300])})"
            decisions.append(Decision(number, pull["head"]["sha"], None, (reason,)))
    return sorted(
        decisions,
        key=lambda item: (item.outcome is not Outcome.OWNER_COMMIT, item.number),
    )


def render(
    stops: list[str], decisions: list[Decision], unreported: list[str] | None = None
) -> str:
    lines = ["## Factory merge: report only", "", "Nothing was merged or changed.", ""]
    if stops:
        lines += [
            "Everything would wait, whatever each line below says:",
            "",
            *(f"- {stop}" for stop in stops),
            "",
        ]
    if unreported:
        lines += [
            "These stops need a stop report on the item (the template is in "
            + "`.github/guide/stop-report.md`):",
            "",
            *(f"- {line}" for line in unreported),
            "",
        ]
    lines += [f"- #{item.number} ({item.commit}) {item}." for item in decisions]
    if not decisions:
        lines.append("There are no open pull requests.")
    ready = [item.number for item in decisions if item.merges]
    if ready and not stops:
        lines += ["", f"The next one to merge would be #{ready[0]}."]
    return "\n".join(lines) + "\n"


def main() -> int:
    policy = Policy.load()
    failed = False
    try:
        rules = policy.merge_rules()
        github = ReadOnlyGitHub.from_environment()
        if (left := github.requests_left()) < KEEP_FOR_THE_GATE:
            text = (
                "## Factory merge: no new report\n\n"
                f"GitHub allows {left} more requests this hour, and the gate may need "
                "them. A later run will make the next report.\n"
            )
        else:
            text = render(
                stop_reasons(github, policy),
                decide_all(github, policy, rules),
                missing_reports(github, policy),
            )
    except (GitHubError, SettingsError) as error:
        failed = True
        text = f"## Factory merge: nothing can merge\n\n{safe(str(error))}\n"
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
