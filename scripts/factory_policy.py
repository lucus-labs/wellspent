"""Fail-closed admission and pull-request scope checks for the software factory."""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

POLICY_FILE = Path(__file__).resolve().parents[1] / ".github" / "agentic-policy.json"
API_ROOT = "https://api.github.com"
ISSUE_REFERENCE = re.compile(
    r"(?im)^\s*(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)\b"
)
PARENT_REFERENCE = re.compile(r"#(\d+)")
RISK_LEVELS = {"routine": 0, "sensitive": 1, "boundary": 2}
ADMISSION_RUN_TITLE = re.compile(r"^Factory admission #\d+ \[(?P<label>[^\]]+)\]$")
FOCUSED_CHECK_COMMAND = re.compile(
    r"^(?:\.venv/bin/python -m pytest |python -m pytest |"
    r"npm run test:run(?:\s|$)|ruff (?:check|format)(?:\s|$)|"
    r"mypy (?:\S|$)|docker compose )"
)
MAX_ISSUE_EVENTS = 1000
MAX_PULL_FILES = 300


class PolicyError(Exception):
    """A policy or evidence check failed."""


class IssueEventsSource(Protocol):
    def issue_events(self, number: int) -> list[dict[str, Any]]: ...


def load_policy() -> dict[str, Any]:
    try:
        policy = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise PolicyError(f"Unable to load factory policy: {error}") from error
    if policy.get("schema_version") != 1:
        raise PolicyError("Unsupported factory policy schema")
    if not isinstance(policy.get("allowed_paths"), list) or not policy["allowed_paths"]:
        raise PolicyError("Factory policy has no allowed paths")
    if not isinstance(policy.get("limits"), dict):
        raise PolicyError("Factory policy has no limits")
    return policy


def normalize_path_pattern(pattern: str) -> str:
    if pattern == "**":
        return pattern
    if (
        not pattern
        or pattern.startswith("/")
        or "\\" in pattern
        or any(part in ("", ".", "..") for part in pattern.rstrip("/").split("/"))
        or ("*" in pattern and not pattern.endswith("/**"))
        or ("*" in pattern[:-3] if pattern.endswith("/**") else False)
    ):
        raise PolicyError(f"Invalid repository path or scope pattern: {pattern!r}")
    return pattern


def path_matches(path: str, pattern: str) -> bool:
    path = normalize_path_pattern(path)
    pattern = normalize_path_pattern(pattern)
    if pattern == "**":
        return True
    if pattern.endswith("/**"):
        return path.startswith(pattern[:-3] + "/")
    return path == pattern


def path_is_allowed(path: str, policy: dict[str, Any]) -> bool:
    normalize_path_pattern(path)
    if any(
        fnmatch.fnmatchcase(path, pattern)
        for pattern in policy["excluded_path_patterns"]
    ):
        return False
    return any(path_matches(path, pattern) for pattern in policy["allowed_paths"])


def scope_is_within(scope: str, parent_scope: str) -> bool:
    scope = normalize_path_pattern(scope)
    parent_scope = normalize_path_pattern(parent_scope)
    if parent_scope == "**":
        return True
    if scope == parent_scope:
        return True
    if parent_scope.endswith("/**"):
        parent_root = parent_scope[:-3]
        if scope.endswith("/**"):
            return scope[:-3].startswith(parent_root + "/")
        return scope.startswith(parent_root + "/")
    return False


def parse_paths(value: str) -> list[str]:
    paths = []
    for line in value.splitlines():
        path = re.sub(r"^\s*[-*]\s*", "", line.strip()).strip("`").strip()
        if path:
            paths.append(normalize_path_pattern(path))
    if not paths:
        raise PolicyError("Ticket has no allowed paths")
    return paths


def issue_sections(body: str) -> dict[str, str]:
    matches = list(re.finditer(r"(?m)^###\s+(.+?)\s*$", body))
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        sections[match.group(1).strip().casefold()] = body[match.end() : end].strip()
    return sections


def required_field(
    sections: dict[str, str], label: str, *, allow_none: bool = False
) -> str:
    value = sections.get(label.casefold(), "").strip()
    invalid_values = {"_no response_"} | (set() if allow_none else {"none"})
    if not value or value.casefold() in invalid_values:
        raise PolicyError(f"Ticket is missing required field: {label}")
    return value


def bounded_integer(value: str, label: str, maximum: int) -> int:
    if not re.fullmatch(r"\d+", value.strip()):
        raise PolicyError(f"{label} must be a non-negative integer")
    number = int(value)
    if number < 1 or number > maximum:
        raise PolicyError(f"{label} must be between 1 and {maximum}")
    return number


def validate_scope(paths: list[str], parent_paths: list[str]) -> None:
    for path in paths:
        if not any(scope_is_within(path, parent) for parent in parent_paths):
            raise PolicyError(f"Requested path is outside its approved scope: {path}")


def validate_policy_scope(paths: list[str], policy: dict[str, Any]) -> None:
    validate_scope(paths, policy["allowed_paths"])
    for path in paths:
        if not path.endswith("/**") and not path_is_allowed(path, policy):
            raise PolicyError(f"Requested path is excluded by factory policy: {path}")


def validate_goal_body(body: str, policy: dict[str, Any]) -> list[str]:
    sections = issue_sections(body)
    for label in (
        "Objective",
        "Measurable success condition",
        "Allowed scope",
        "Explicit non-goals",
        "Maximum risk tier",
        "Required evidence",
        "Pause and stop conditions",
        "Execution boundaries",
    ):
        required_field(sections, label)
    boundaries = (
        "Required automated verification remains enabled.",
        "Changes outside the allowed scope require human approval.",
        "Automation may pause itself but may not unpause itself.",
        "No autonomous merge, release, deployment, financial action, or secret access is authorized.",
    )
    execution_boundaries = sections["execution boundaries"]
    for boundary in boundaries:
        checkbox = re.compile(rf"(?im)^\s*[-*]\s*\[x\]\s*{re.escape(boundary)}\s*$")
        if not checkbox.search(execution_boundaries):
            raise PolicyError(f"Goal must accept execution boundary: {boundary}")
    risk = required_field(sections, "Maximum risk tier").casefold()
    if risk not in RISK_LEVELS:
        raise PolicyError(f"Unknown goal risk tier: {risk}")

    max_concurrent = policy["limits"]["max_concurrent_assignments"]
    max_assignments = policy["limits"]["assignments_per_utc_day"]
    bounded_integer(
        required_field(sections, "Maximum active coding-agent sessions"),
        "Maximum active coding-agent sessions",
        max_concurrent,
    )
    bounded_integer(
        required_field(sections, "Assignment budget"),
        "Assignment budget",
        max_assignments,
    )
    paths = parse_paths(required_field(sections, "Allowed paths"))
    validate_policy_scope(paths, policy)
    return paths


def validate_work_body(
    body: str, policy: dict[str, Any]
) -> tuple[int, list[str], list[int]]:
    sections = issue_sections(body)
    for label in (
        "Work type",
        "Problem or goal",
        "Scope and non-goals",
        "Risk tier",
        "Priority",
        "Dependencies",
        "Acceptance criteria",
        "Validation plan",
        "Rollback or safe reversal",
    ):
        required_field(sections, label, allow_none=label == "Dependencies")
    work_type = required_field(sections, "Work type").casefold()
    if work_type not in {
        "research",
        "product-triage",
        "planning",
        "implementation",
        "qa",
        "security-review",
        "docs-sync",
        "release-readiness",
    }:
        raise PolicyError(f"Unknown work type: {work_type}")
    risk = required_field(sections, "Risk tier").casefold()
    if risk not in RISK_LEVELS:
        raise PolicyError(f"Unknown work-item risk tier: {risk}")
    priority = required_field(sections, "Priority")
    if priority not in {"P0", "P1", "P2", "P3"}:
        raise PolicyError(f"Unknown work-item priority: {priority}")
    validation = required_field(sections, "Validation plan")
    validation_items = [
        re.sub(r"^\s*[-*]\s*", "", line).strip()
        for line in validation.splitlines()
        if line.strip()
    ]
    if "./scripts/build.sh" not in validation_items:
        raise PolicyError("Validation plan must include ./scripts/build.sh")
    if not any(
        FOCUSED_CHECK_COMMAND.match(item)
        for item in validation_items
        if item != "./scripts/build.sh"
    ):
        raise PolicyError(
            "Validation plan must include a recognized focused test or check command"
        )
    parent_text = required_field(sections, "Approved parent issue")
    parent_matches = PARENT_REFERENCE.findall(parent_text)
    if len(parent_matches) != 1:
        raise PolicyError("Approved parent issue must link to an issue number")
    paths = parse_paths(required_field(sections, "Allowed paths"))
    validate_policy_scope(paths, policy)
    dependencies = parse_dependencies(
        required_field(sections, "Dependencies", allow_none=True)
    )
    return int(parent_matches[0]), paths, dependencies


def parse_dependencies(value: str) -> list[int]:
    if value.strip().casefold() == "none":
        return []
    dependencies = []
    for line in value.splitlines():
        entry = re.sub(r"^\s*[-*]\s*", "", line.strip())
        match = re.fullmatch(r"#?(\d+)", entry)
        if not match:
            raise PolicyError("Dependencies must be issue numbers or the word None")
        dependencies.append(int(match.group(1)))
    if not dependencies or len(set(dependencies)) != len(dependencies):
        raise PolicyError("Dependencies must be non-empty and unique")
    return dependencies


class GitHub:
    def __init__(self, token: str, repository: str):
        if not token:
            raise PolicyError("GITHUB_TOKEN is required")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise PolicyError("GITHUB_REPOSITORY is invalid")
        self.token = token
        self.repository = repository

    def request(
        self, method: str, endpoint: str, payload: dict[str, Any] | None = None
    ) -> Any:
        data = json.dumps(payload).encode() if payload is not None else None
        request = Request(
            f"{API_ROOT}/repos/{self.repository}/{endpoint.lstrip('/')}",
            data=data,
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
                "User-Agent": "wellspent-factory-policy",
            },
        )
        try:
            with urlopen(request, timeout=20) as response:
                body = response.read()
        except HTTPError as error:
            raise PolicyError(
                f"GitHub API request failed with HTTP {error.code}"
            ) from error
        except (TimeoutError, URLError) as error:
            raise PolicyError(f"GitHub API request failed: {error}") from error
        if not body:
            return None
        try:
            return json.loads(body)
        except json.JSONDecodeError as error:
            raise PolicyError("GitHub API returned malformed JSON") from error

    def pages(self, endpoint: str, max_pages: int) -> list[Any]:
        results = []
        for page in range(1, max_pages + 1):
            separator = "&" if "?" in endpoint else "?"
            response = self.request(
                "GET", f"{endpoint}{separator}per_page=100&page={page}"
            )
            if not isinstance(response, list):
                raise PolicyError(
                    "GitHub API returned an unexpected paginated response"
                )
            results.extend(response)
            if len(response) < 100:
                return results
        raise PolicyError("GitHub API result exceeded the configured safety bound")

    def issue(self, number: int) -> dict[str, Any]:
        result = self.request("GET", f"issues/{number}")
        if not isinstance(result, dict) or "pull_request" in result:
            raise PolicyError(f"#{number} is not a repository issue")
        return result

    def issue_events(self, number: int) -> list[dict[str, Any]]:
        return self.pages(f"issues/{number}/events", MAX_ISSUE_EVENTS // 100)

    def issues_by_label(self, label: str, state: str) -> list[dict[str, Any]]:
        query = urlencode({"state": state, "labels": label})
        issues = self.pages(f"issues?{query}", MAX_ISSUE_EVENTS // 100)
        return [issue for issue in issues if "pull_request" not in issue]

    def add_labels(self, number: int, label_names: list[str]) -> None:
        self.request("POST", f"issues/{number}/labels", {"labels": label_names})

    def workflow_runs_since(self, date: str) -> dict[str, Any]:
        query = urlencode(
            {"event": "issues", "created": f">={date}T00:00:00Z", "per_page": 100}
        )
        result = self.request(
            "GET", f"actions/workflows/factory-admission.yml/runs?{query}"
        )
        if not isinstance(result, dict) or not isinstance(
            result.get("workflow_runs"), list
        ):
            raise PolicyError(
                "GitHub Actions returned an unexpected workflow-runs response"
            )
        if result.get("total_count", 0) > 100:
            raise PolicyError("Daily admission history exceeded the safety bound")
        return result

    def pull_files(self, number: int) -> list[dict[str, Any]]:
        files = self.pages(f"pulls/{number}/files", MAX_PULL_FILES // 100 + 1)
        if len(files) > MAX_PULL_FILES:
            raise PolicyError("Pull request file list exceeded the safety bound")
        return files


def labels(issue: dict[str, Any]) -> set[str]:
    return {entry.get("name", "") for entry in issue.get("labels", [])}


def require_repository_permission_gate(policy: dict[str, Any]) -> None:
    gate = policy.get("repository_permission_gate")
    delivery = policy.get("delivery")
    if (
        not isinstance(gate, dict)
        or type(gate.get("main_branch_protection_required")) is not bool
        or type(gate.get("main_branch_protection_confirmed")) is not bool
    ):
        raise PolicyError("Factory is paused: invalid main-branch protection policy")
    if (
        gate["main_branch_protection_required"]
        and not gate["main_branch_protection_confirmed"]
    ):
        raise PolicyError(
            "Factory is paused: required main-branch protections are not confirmed"
        )
    if (
        not isinstance(delivery, dict)
        or delivery.get("same_repository_pull_requests_only") is not True
        or delivery.get("direct_push_to_main") is not False
        or delivery.get("autonomous_merge") is not False
    ):
        raise PolicyError("Factory is paused: invalid pull-request delivery policy")


def last_label_event(
    github: IssueEventsSource, issue_number: int, label_names: set[str]
) -> dict[str, Any] | None:
    relevant = []
    for event in github.issue_events(issue_number):
        label = event.get("label") or {}
        if (
            event.get("event") in {"labeled", "unlabeled"}
            and label.get("name") in label_names
        ):
            relevant.append(event)
    if not relevant:
        return None
    if any(not isinstance(event.get("created_at"), str) for event in relevant):
        raise PolicyError("Issue label history has no reliable timestamps")
    return max(
        relevant,
        key=lambda event: (
            event["created_at"],
            int(event.get("id", 0)),
        ),
    )


def require_maintainer_label(
    github: GitHub, issue: dict[str, Any], label_name: str, policy: dict[str, Any]
) -> None:
    if label_name not in labels(issue):
        raise PolicyError(f"Issue #{issue['number']} lacks required label {label_name}")
    event = last_label_event(github, issue["number"], {label_name})
    actor = ((event or {}).get("actor") or {}).get("login")
    if not actor or actor.casefold() not in {
        login.casefold() for login in policy["maintainer_logins"]
    }:
        raise PolicyError(
            f"Issue #{issue['number']} approval is not from an authorized maintainer"
        )


def require_active_control(github: GitHub, policy: dict[str, Any]) -> None:
    require_repository_permission_gate(policy)
    names = policy["labels"]
    matches = github.issues_by_label(names["control_issue"], "all")
    if len(matches) != 1:
        raise PolicyError("Factory is paused: exactly one control issue must exist")
    issue = matches[0]
    if issue.get("state") != "open":
        raise PolicyError("Factory is paused: its control issue is not open")
    mode_labels = {names["active"], names["shadow"], names["paused"]}
    current_modes = labels(issue) & mode_labels
    if len(current_modes) != 1 or names["active"] not in current_modes:
        raise PolicyError("Factory is not active")
    event = last_label_event(github, issue["number"], mode_labels)
    event_label = ((event or {}).get("label") or {}).get("name")
    actor = ((event or {}).get("actor") or {}).get("login")
    if (
        event_label != names["active"]
        or not actor
        or actor.casefold()
        not in {login.casefold() for login in policy["maintainer_logins"]}
    ):
        raise PolicyError(
            "Factory is paused: active mode was not set by an authorized maintainer"
        )


def validate_approved_work_item(
    github: GitHub, issue: dict[str, Any], policy: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    if issue.get("state") != "open":
        raise PolicyError(f"Work item #{issue['number']} is not open")
    require_maintainer_label(github, issue, policy["labels"]["work_approved"], policy)
    parent_number, work_paths, dependencies = validate_work_body(
        issue.get("body") or "", policy
    )
    goal = github.issue(parent_number)
    if goal.get("state") != "open":
        raise PolicyError(f"Parent goal #{parent_number} is not open")
    require_maintainer_label(github, goal, policy["labels"]["goal_approved"], policy)
    goal_paths = validate_goal_body(goal.get("body") or "", policy)
    goal_risk = issue_sections(goal.get("body") or "")["maximum risk tier"].casefold()
    work_risk = issue_sections(issue.get("body") or "")["risk tier"].casefold()
    if RISK_LEVELS[work_risk] > RISK_LEVELS[goal_risk]:
        raise PolicyError("Work-item risk exceeds its approved goal")
    validate_scope(work_paths, goal_paths)
    for dependency_number in dependencies:
        dependency = github.issue(dependency_number)
        if dependency.get("state") != "closed":
            raise PolicyError(f"Blocking dependency #{dependency_number} is not closed")
    return goal, work_paths


def goal_assignment_budget(goal_body: str, policy: dict[str, Any]) -> int:
    sections = issue_sections(goal_body)
    return bounded_integer(
        required_field(sections, "Assignment budget"),
        "Assignment budget",
        policy["limits"]["assignments_per_utc_day"],
    )


def count_goal_assignments(
    issue_bodies: list[str], goal_number: int, policy: dict[str, Any]
) -> int:
    count = 0
    for body in issue_bodies:
        parent_number, _, _ = validate_work_body(body, policy)
        if parent_number == goal_number:
            count += 1
    return count


def require_goal_budget(
    goal_body: str, prior_assignments: int, policy: dict[str, Any]
) -> None:
    if prior_assignments >= goal_assignment_budget(goal_body, policy):
        raise PolicyError("Approved goal assignment budget is exhausted")


def reserved_assignment_count(
    workflow_runs: list[dict[str, Any]], total_count: int, current_run_id: str
) -> int:
    if len(workflow_runs) != total_count:
        raise PolicyError("Daily assignment evidence is incomplete")
    admission_runs = []
    current_present = False
    for run in workflow_runs:
        title = run.get("display_title")
        match = ADMISSION_RUN_TITLE.fullmatch(title) if isinstance(title, str) else None
        if not match:
            raise PolicyError("Daily assignment evidence has an unrecognized run title")
        if match.group("label") == "factory:approved":
            admission_runs.append(run)
            current_present = current_present or str(run.get("id")) == current_run_id
        elif str(run.get("id")) == current_run_id:
            raise PolicyError(
                "Current workflow run is not an approved admission attempt"
            )
    return len(admission_runs) if current_present else len(admission_runs) + 1


def ensure_single_active_assignment(
    active_issue_numbers: list[int], issue_number: int
) -> None:
    if any(number != issue_number for number in active_issue_numbers):
        raise PolicyError(
            "Factory concurrency limit reached by another active work item"
        )


def check_admission(
    github: GitHub, issue_number: int, run_id: str, policy: dict[str, Any]
) -> None:
    names = policy["labels"]
    require_active_control(github, policy)
    issue = github.issue(issue_number)
    if names["work_admitted"] in labels(issue):
        raise PolicyError(f"Work item #{issue_number} has already been admitted")
    goal, _ = validate_approved_work_item(github, issue, policy)

    admitted_issues = github.issues_by_label(names["work_admitted"], "all")
    require_goal_budget(
        goal.get("body") or "",
        count_goal_assignments(
            [item.get("body") or "" for item in admitted_issues],
            goal["number"],
            policy,
        ),
        policy,
    )

    in_progress = github.issues_by_label(names["work_in_progress"], "open")
    ensure_single_active_assignment(
        [item["number"] for item in in_progress], issue_number
    )

    now = datetime.now(UTC)
    runs = github.workflow_runs_since(now.date().isoformat())
    reservations = reserved_assignment_count(
        runs["workflow_runs"], runs["total_count"], run_id
    )
    if reservations > policy["limits"]["assignments_per_utc_day"]:
        raise PolicyError("Daily assignment budget is exhausted")

    github.add_labels(
        issue_number,
        [names["work_admitted"], names["work_in_progress"]],
    )


def check_pull_request(
    github: GitHub, event: dict[str, Any], policy: dict[str, Any]
) -> None:
    pull = event.get("pull_request")
    if not isinstance(pull, dict):
        raise PolicyError("Pull request event is missing")
    if pull.get("base", {}).get("ref") != "main":
        raise PolicyError("Factory pull requests must target main")
    if pull.get("head", {}).get("repo", {}).get("full_name") != github.repository:
        raise PolicyError("Factory pull requests must originate in this repository")
    current_pull = github.request("GET", f"pulls/{pull['number']}")
    if current_pull.get("head", {}).get("sha") != pull.get("head", {}).get(
        "sha"
    ) or current_pull.get("base", {}).get("sha") != pull.get("base", {}).get("sha"):
        raise PolicyError("Pull request changed after this validation run started")
    references = {
        int(number) for number in ISSUE_REFERENCE.findall(pull.get("body") or "")
    }
    if len(references) != 1:
        raise PolicyError(
            "Pull request body must close exactly one factory work-item issue"
        )
    issue = github.issue(references.pop())
    names = policy["labels"]
    if names["work_in_progress"] not in labels(issue):
        raise PolicyError("Linked work item has not been admitted by the factory")
    goal, ticket_paths = validate_approved_work_item(github, issue, policy)
    goal_paths = validate_goal_body(goal.get("body") or "", policy)
    changed = github.pull_files(pull["number"])
    if not changed:
        raise PolicyError("Pull request contains no changed files")
    for entry in changed:
        path = entry.get("filename")
        if not isinstance(path, str) or not path_is_allowed(path, policy):
            raise PolicyError(
                f"Changed file is outside the factory allowlist: {path!r}"
            )
        if not any(path_matches(path, pattern) for pattern in ticket_paths):
            raise PolicyError(f"Changed file is outside the work-item scope: {path}")
        if not any(path_matches(path, pattern) for pattern in goal_paths):
            raise PolicyError(
                f"Changed file is outside the approved-goal scope: {path}"
            )


def load_event() -> dict[str, Any]:
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        raise PolicyError("GITHUB_EVENT_PATH is required")
    try:
        event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise PolicyError(f"Unable to read GitHub event: {error}") from error
    if not isinstance(event, dict):
        raise PolicyError("GitHub event payload is not an object")
    return event


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("admission", "check-pr"))
    args = parser.parse_args()
    try:
        policy = load_policy()
        github = GitHub(
            os.environ.get("GITHUB_TOKEN", ""),
            os.environ.get("GITHUB_REPOSITORY", ""),
        )
        if args.command == "admission":
            issue = load_event().get("issue")
            issue_number = issue.get("number") if isinstance(issue, dict) else None
            run_id = os.environ.get("GITHUB_RUN_ID", "")
            if not isinstance(issue_number, int) or not run_id:
                raise PolicyError("Issue number and workflow run ID are required")
            check_admission(github, issue_number, run_id, policy)
            print(f"Work item #{issue_number} admitted and concurrency slot reserved.")
        else:
            check_pull_request(github, load_event(), policy)
            print("Pull request is within its approved factory path scope.")
    except PolicyError as error:
        print(f"Factory policy denied: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
