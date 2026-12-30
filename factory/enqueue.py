"""Put the next pull request that could merge into GitHub's merge queue.

This runs only when policy.json's `merge.mode` is `merge`. In `report` mode it stops
before it asks for the merger App's key, so it never reads it. It only ever calls
`enqueuePullRequest`, which still makes the queue test the change with the latest `main`.
It never merges directly and never turns on auto-merge.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

from factory.app import merger_sign_in, sign_out
from factory.gate import Outcome, safe
from factory.github import GitHub, GitHubError
from factory.merge import (
    KEEP_FOR_THE_GATE,
    Decision,
    ReadOnlyGitHub,
    decide,
    decide_all,
    stop_reasons,
)
from factory.policy import MergeRules, Policy, SettingsError

# The head is the commit that was judged. If the branch has moved on, GitHub refuses.
ENQUEUE = (
    "mutation($pull: ID!, $head: GitObjectID!) {"
    " enqueuePullRequest(input: {pullRequestId: $pull, expectedHeadOid: $head}) {"
    " mergeQueueEntry { id } } }"
)
IN_QUEUE = (
    "query($pull: ID!) { node(id: $pull) { ... on PullRequest { isInMergeQueue } } }"
)
# Only these can be queued by themselves. A Tier 3 change stays with the owner.
MAY_QUEUE = (Outcome.OPEN, Outcome.STORY)


def wait_reasons(
    github: ReadOnlyGitHub,
    policy: Policy,
    rules: MergeRules,
    judged: Decision,
) -> list[str]:
    """Look again, right now, and return every reason not to queue this pull request.

    This covers a stop on the item, its story and feature, or on the line, main going
    red or a revert, and the head having moved. Nothing from the earlier judgment counts.
    """
    reasons = list(stop_reasons(github, policy))
    now = decide(github, policy, rules, judged.number)
    if now.commit != judged.commit:
        reasons.append(f"its head moved from {judged.commit} to {now.commit}")
    if now.outcome not in MAY_QUEUE:
        reasons.append("it isn't work that can queue itself")
    if not now.merges:
        reasons.append(str(now))
    return reasons


def in_queue(github: ReadOnlyGitHub, number: int) -> bool:
    """Say whether the queue already has this pull request. Unknown counts as no."""
    try:
        node = github.get(f"/pulls/{number}")["node_id"]
        answer = github.request(
            "POST", "/graphql", {"query": IN_QUEUE, "variables": {"pull": node}}
        )
        return answer["data"]["node"]["isInMergeQueue"] is True
    except (GitHubError, LookupError, TypeError, AssertionError):
        return False


def enqueue(
    github: ReadOnlyGitHub,
    policy: Policy,
    rules: MergeRules,
    judged: Decision,
    sign_in: Callable[[], GitHub],
) -> str:
    """Queue one pull request if it still could merge, and say what happened."""
    if reasons := wait_reasons(github, policy, rules, judged):
        return f"#{judged.number} would wait: {'; '.join(reasons)}."
    pull = github.get(f"/pulls/{judged.number}")
    app = sign_in()
    try:
        answer = app.request(
            "POST",
            "/graphql",
            {
                "query": ENQUEUE,
                "variables": {"pull": pull["node_id"], "head": judged.commit},
            },
        )
    finally:
        sign_out(app)
    if not isinstance(answer, dict) or answer.get("errors") or not answer.get("data"):
        raise GitHubError(f"GitHub didn't queue #{judged.number}.")
    return f"#{judged.number} ({judged.commit}) was put in the merge queue."


def run(
    github: ReadOnlyGitHub,
    policy: Policy,
    rules: MergeRules,
    sign_in: Callable[[], GitHub],
) -> str:
    """Queue the first pull request that could merge, unless something is stopped."""
    if rules.mode != "merge":
        return "The merge mode is `report`, so nothing was queued.\n"
    if stops := stop_reasons(github, policy):
        return "Nothing was queued: " + " ".join(stops) + "\n"
    ready = [
        item
        for item in decide_all(github, policy, rules)
        if item.merges
        and item.outcome in MAY_QUEUE
        and not in_queue(github, item.number)
    ]
    if not ready:
        return "Nothing was queued: no pull request could merge.\n"
    return enqueue(github, policy, rules, ready[0], sign_in) + "\n"


def main(argv: list[str]) -> int:
    policy = Policy.load()
    try:
        rules = policy.merge_rules()
    except SettingsError as error:
        # An unreadable setting never means merge.
        if argv == ["mode"]:
            print("mode=report")
            return 0
        print(f"Nothing was queued: {safe(str(error))}")
        return 1
    if argv == ["mode"]:
        print(f"mode={rules.mode}")
        return 0

    try:
        github = ReadOnlyGitHub.from_environment()
        if (left := github.requests_left()) < KEEP_FOR_THE_GATE:
            print(f"Nothing was queued: only {left} requests are left this hour.")
            return 0
        text = run(
            github,
            policy,
            rules,
            lambda: merger_sign_in(github.repo, github.api_url),
        )
        failed = False
    except GitHubError as error:
        text, failed = f"Nothing was queued: {safe(str(error))}\n", True
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(f"## Factory merge: queue\n\n{text}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
