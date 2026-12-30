"""Choose the next issue for an agent. Prints the choice and changes nothing.

Whatever runs this (a Copilot app schedule or a workflow) assigns the issue itself.
Run only one of those at a time.
"""

import json
import re
import sys
from typing import Any

from factory.cord import line_stop, revert_stop, stop_with_parents
from factory.gate import owner_labeled_at, same_login
from factory.github import GitHub, GitHubError
from factory.policy import Policy, feature_names, folders_in, is_plain_path, is_under


def _wait(reason: str, skipped: dict[int, str] | None = None) -> dict[str, Any]:
    return {"issue": None, "reason": reason, "skipped": skipped or {}}


def _changed_paths(github: GitHub, number: int) -> list[str]:
    return [
        path
        for item in github.get_all(f"/pulls/{number}/files")
        for path in (item["filename"], item.get("previous_filename"))
        if path
    ]


def _is_agent_pull(policy: Policy, pull: dict[str, Any]) -> bool:
    return any(
        same_login(pull["user"], login) for login in policy.picker["agent_logins"]
    ) or pull["head"]["ref"].startswith(policy.picker["agent_branch_prefix"])


def _skip_reason(
    github: GitHub,
    policy: Policy,
    issue: dict[str, Any],
    paths_in_use: dict[int, list[str]],
) -> str | None:
    number = issue["number"]
    if not same_login(issue["user"], policy.owner):
        return "It wasn't written by the owner."
    if why := stop_with_parents(github, policy, issue):
        return f"Stopped: {why}"
    if owner_labeled_at(github, policy, number, policy.labels["ready"]) is None:
        return "The owner needs to add the ready label again."
    if issue["assignees"]:
        return "It's already assigned."
    if not issue["locked"]:
        return "It isn't locked."
    if any(
        not same_login(comment["user"], policy.owner)
        for comment in github.get_all(f"/issues/{number}/comments")
    ):
        return "It has a comment from someone else."

    folders = folders_in(issue["body"])
    if not folders:
        return "It doesn't list any folders."
    if not all(is_plain_path(folder) for folder in folders):
        return "A listed folder isn't a plain path."
    if max(policy.tier_of_folder(folder) for folder in folders) > 1:
        return "It lists a folder above Tier 1."

    features = feature_names([f"{folder}/" for folder in folders])
    for other, paths in paths_in_use.items():
        if features & feature_names(paths) or any(
            is_under(path, folder) or is_under(folder, path)
            for path in paths
            for folder in folders
        ):
            return f"#{other} covers the same area."
    return None


def pick(github: GitHub, policy: Policy) -> dict[str, Any]:
    if why := line_stop(github, policy):
        return _wait(why)
    if why := revert_stop(github, policy):
        return _wait(why)

    # Forks can't merge here, so a stranger's pull request must not hold up the queue.
    pulls = [
        pull
        for pull in github.get_all("/pulls?state=open")
        if pull["head"]["repo"] and pull["head"]["repo"]["full_name"] == github.repo
    ]
    agent_pulls = [pull for pull in pulls if _is_agent_pull(policy, pull)]
    # An assigned issue counts too until one of those pull requests mentions it.
    waiting = [
        issue
        for issue in github.get_all("/issues?state=open&assignee=*")
        if "pull_request" not in issue
        and any(
            same_login(user, login)
            for user in issue["assignees"]
            for login in policy.picker["agent_logins"]
        )
        and not any(
            re.search(rf"#{issue['number']}\b", pull["body"] or "")
            for pull in agent_pulls
        )
    ]
    limit = policy.picker["max_open_agent_prs"]
    if len(agent_pulls) + len(waiting) >= limit:
        return _wait(f"The limit of {limit} open agent pull requests is reached.")

    paths_in_use = {
        pull["number"]: _changed_paths(github, pull["number"]) for pull in pulls
    }
    for pull in agent_pulls:
        if not paths_in_use[pull["number"]]:
            return _wait(f"Agent pull request #{pull['number']} has no changes yet.")

    for issue in waiting:
        folders = folders_in(issue["body"])
        if not folders:
            return _wait(f"Assigned issue #{issue['number']} doesn't list any folders.")
        # The slash marks each one as a folder when feature names are read.
        paths_in_use[issue["number"]] = [
            path for folder in folders for path in (folder, f"{folder}/")
        ]

    skipped: dict[int, str] = {}
    ready = github.get_all(
        f"/issues?state=open&labels={policy.labels['ready']}&sort=created&direction=asc"
    )
    for issue in ready:
        if "pull_request" in issue:
            continue
        reason = _skip_reason(github, policy, issue, paths_in_use)
        if reason is None:
            return {
                "issue": issue["number"],
                "reason": "Ready to assign.",
                "skipped": skipped,
            }
        skipped[issue["number"]] = reason
    return _wait("No issue is ready.", skipped)


def main() -> int:
    try:
        result = pick(GitHub.from_environment(), Policy.load())
    except GitHubError as error:
        print(json.dumps(_wait(f"Couldn't finish: {error}")))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
