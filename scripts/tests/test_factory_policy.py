from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from scripts.factory_policy import (
    PolicyError,
    count_goal_assignments,
    ensure_single_active_assignment,
    goal_assignment_budget,
    last_label_event,
    load_policy,
    normalize_path_pattern,
    parse_dependencies,
    parse_paths,
    path_is_allowed,
    path_matches,
    require_active_control,
    require_goal_budget,
    require_repository_permission_gate,
    reserved_assignment_count,
    scope_is_within,
    validate_goal_body,
    validate_work_body,
)

POLICY = load_policy()
BOUNDED_POLICY = {
    **POLICY,
    "allowed_paths": ["src/web/src/**", "src/api/**", "src/taxdata/**"],
    "excluded_path_patterns": ["**/pyproject.toml", "src/api/Dockerfile"],
}


def test_path_allowlist_matches_only_repository_files_in_allowed_subtrees() -> None:
    assert path_matches("src/engine/projection.py", "src/engine/**")
    assert path_matches("src/web/src/App.vue", "src/web/src/**")
    assert not path_matches("src/web/package.json", "src/web/src/**")
    assert not path_matches(".github/workflows/ci.yml", "src/web/src/**")
    for path in (
        "src/api/app/main.py",
        "src/engine/__init__.py",
        "src/taxdata/__init__.py",
        "src/web/src/App.vue",
    ):
        assert path_is_allowed(path, POLICY)
    assert path_is_allowed("src/api/app/main.py", BOUNDED_POLICY)
    assert not path_is_allowed("src/api/pyproject.toml", BOUNDED_POLICY)
    assert not path_is_allowed("src/api/Dockerfile", BOUNDED_POLICY)
    assert not path_is_allowed("deploy/docker-compose.yml", BOUNDED_POLICY)


@pytest.mark.parametrize(
    "path",
    [
        "../src/api/app/main.py",
        "/etc/passwd",
        "src\\api\\app\\main.py",
        "src/api/../taxdata",
    ],
)
def test_path_patterns_reject_traversal_and_non_posix_paths(path: str) -> None:
    with pytest.raises(PolicyError):
        normalize_path_pattern(path)


def test_scopes_can_narrow_but_not_expand_an_approved_subtree() -> None:
    assert scope_is_within("src/engine/calculations/**", "src/engine/**")
    assert scope_is_within("src/engine/calculations/projection.py", "src/engine/**")
    assert not scope_is_within("src/taxdata/**", "src/engine/**")
    assert not scope_is_within("src/engine/**", "src/engine/calculations/**")


def test_parse_paths_requires_explicit_entries() -> None:
    assert parse_paths("src/web/src/**\n- src/api/tests/test_proxy.py") == [
        "src/web/src/**",
        "src/api/tests/test_proxy.py",
    ]
    with pytest.raises(PolicyError, match="no allowed paths"):
        parse_paths("")


def test_dependencies_are_explicit_issue_numbers_and_unique() -> None:
    assert parse_dependencies("None") == []
    assert parse_dependencies("#12\n- #13") == [12, 13]
    with pytest.raises(PolicyError, match="issue numbers"):
        parse_dependencies("Blocked by unknown external system")
    with pytest.raises(PolicyError, match="unique"):
        parse_dependencies("#12\n#12")


def test_daily_budget_counts_every_attempt_and_fails_closed() -> None:
    runs = [
        {"id": 1, "display_title": "Factory admission #21 [factory:approved]"},
        {"id": 2, "display_title": "Factory admission #22 [factory:approved]"},
        {"id": 3, "display_title": "Factory admission #23 [needs-triage]"},
    ]
    assert reserved_assignment_count(runs, 3, "2") == 2
    assert reserved_assignment_count(runs, 3, "4") == 3
    with pytest.raises(PolicyError, match="evidence is incomplete"):
        reserved_assignment_count(runs, 4, "2")
    with pytest.raises(PolicyError, match="unrecognized run title"):
        reserved_assignment_count([{"id": 5}], 1, "5")


def test_concurrency_gate_rejects_another_active_work_item() -> None:
    ensure_single_active_assignment([12], 12)
    with pytest.raises(PolicyError, match="concurrency limit"):
        ensure_single_active_assignment([12, 13], 12)


def test_optional_main_protection_does_not_block_admission() -> None:
    require_repository_permission_gate(POLICY)


@pytest.mark.parametrize("mode", ["factory:active", "factory:paused"])
def test_optional_protection_preserves_control_issue_pause(mode: str) -> None:
    github = MagicMock()
    github.issues_by_label.return_value = [
        {"number": 1, "state": "open", "labels": [{"name": mode}]}
    ]
    github.issue_events.return_value = [
        {
            "id": 1,
            "event": "labeled",
            "label": {"name": mode},
            "actor": {"login": POLICY["maintainer_logins"][0]},
            "created_at": "2026-12-26T20:00:00Z",
        }
    ]
    if mode == "factory:paused":
        with pytest.raises(PolicyError, match="not active"):
            require_active_control(github, POLICY)
    else:
        require_active_control(github, POLICY)


def test_required_main_protection_must_be_confirmed() -> None:
    unconfirmed = {
        **POLICY,
        "repository_permission_gate": {
            "main_branch_protection_required": True,
            "main_branch_protection_confirmed": False,
        },
    }
    with pytest.raises(PolicyError, match="main-branch protections"):
        require_repository_permission_gate(unconfirmed)
    confirmed = {
        **unconfirmed,
        "repository_permission_gate": {
            "main_branch_protection_required": True,
            "main_branch_protection_confirmed": True,
        },
    }
    require_repository_permission_gate(confirmed)


@pytest.mark.parametrize(
    "gate",
    [
        None,
        {},
        {"main_branch_protection_required": False},
        {
            "main_branch_protection_required": "false",
            "main_branch_protection_confirmed": False,
        },
    ],
)
def test_invalid_protection_policy_fails_closed(gate: object) -> None:
    with pytest.raises(PolicyError, match="invalid main-branch protection policy"):
        require_repository_permission_gate(
            {**POLICY, "repository_permission_gate": gate}
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("same_repository_pull_requests_only", False),
        ("direct_push_to_main", True),
        ("autonomous_merge", True),
    ],
)
def test_delivery_policy_requires_pull_requests_without_agent_merges_or_direct_pushes(
    field: str, value: bool
) -> None:
    policy = {**POLICY, "delivery": {**POLICY["delivery"], field: value}}
    with pytest.raises(PolicyError, match="invalid pull-request delivery policy"):
        require_repository_permission_gate(policy)


def test_goal_budget_and_paths_are_bounded_by_machine_policy() -> None:
    goal = """### Objective
Improve the projection form.
### Measurable success condition
The form accepts valid inputs.
### Allowed scope
Frontend changes only.
### Allowed paths
src/web/src/**
### Explicit non-goals
No API changes.
### Maximum risk tier
routine
### Maximum active coding-agent sessions
1
### Assignment budget
5
### Required evidence
./scripts/build.sh
### Pause and stop conditions
Pause if a required check fails.
### Execution boundaries
- [x] Required automated verification remains enabled.
- [x] Changes outside the allowed scope require human approval.
- [x] Automation may pause itself but may not unpause itself.
- [x] No autonomous merge, release, deployment, financial action, or secret access is authorized.
"""
    assert validate_goal_body(goal, BOUNDED_POLICY) == ["src/web/src/**"]
    assert goal_assignment_budget(goal, BOUNDED_POLICY) == 5
    require_goal_budget(goal, 4, BOUNDED_POLICY)
    with pytest.raises(PolicyError, match="budget is exhausted"):
        require_goal_budget(goal, 5, BOUNDED_POLICY)
    with pytest.raises(PolicyError, match="between 1 and 1"):
        validate_goal_body(
            goal.replace(
                "### Maximum active coding-agent sessions\n1",
                "### Maximum active coding-agent sessions\n2",
            ),
            BOUNDED_POLICY,
        )
    with pytest.raises(PolicyError, match="execution boundary"):
        validate_goal_body(
            goal.replace("[x] Required automated", "[ ] Required automated"),
            BOUNDED_POLICY,
        )
    assert validate_goal_body(
        goal.replace("src/web/src/**", "src/taxdata/**"), BOUNDED_POLICY
    ) == ["src/taxdata/**"]
    with pytest.raises(PolicyError, match="outside its approved scope"):
        validate_goal_body(goal.replace("src/web/src/**", "deploy/**"), BOUNDED_POLICY)
    with pytest.raises(PolicyError, match="excluded by factory policy"):
        validate_goal_body(
            goal.replace("src/web/src/**", "src/api/pyproject.toml"),
            BOUNDED_POLICY,
        )


def test_work_item_requires_approved_parent_and_narrow_paths() -> None:
    item = """### Work type
implementation
### Approved parent issue
#123
### Problem or goal
Fix the projection form.
### Scope and non-goals
Frontend only.
### Allowed paths
src/web/src/components/**
### Risk tier
routine
### Priority
P2
### Dependencies
None
### Acceptance criteria
- The form works.
### Validation plan
./scripts/build.sh
- .venv/bin/python -m pytest src/api/tests/test_proxy.py -q
### Rollback or safe reversal
Revert the PR.
"""
    assert validate_work_body(item, BOUNDED_POLICY) == (
        123,
        ["src/web/src/components/**"],
        [],
    )
    assert validate_work_body(
        item.replace("src/web/src/components/**", "src/taxdata/**"), BOUNDED_POLICY
    )[1] == ["src/taxdata/**"]
    with pytest.raises(PolicyError, match="outside its approved scope"):
        validate_work_body(
            item.replace("src/web/src/components/**", "deploy/**"), BOUNDED_POLICY
        )
    with pytest.raises(PolicyError, match="recognized focused"):
        validate_work_body(
            item.replace(
                "- .venv/bin/python -m pytest src/api/tests/test_proxy.py -q",
                "Focused API test.",
            ),
            BOUNDED_POLICY,
        )


def test_goal_assignment_count_is_scoped_to_its_parent_goal() -> None:
    item = """### Work type
implementation
### Approved parent issue
#123
### Problem or goal
Fix the projection form.
### Scope and non-goals
Frontend only.
### Allowed paths
src/web/src/components/**
### Risk tier
routine
### Priority
P2
### Dependencies
None
### Acceptance criteria
- The form works.
### Validation plan
./scripts/build.sh
- .venv/bin/python -m pytest src/api/tests/test_proxy.py -q
### Rollback or safe reversal
Revert the PR.
"""
    other_goal_item = item.replace("#123", "#456")
    assert count_goal_assignments([item, other_goal_item], 123, POLICY) == 1


def test_label_authorization_uses_newest_timestamp_not_api_order() -> None:
    class EventClient:
        @staticmethod
        def issue_events(issue_number: int) -> list[dict[str, object]]:
            del issue_number
            return [
                {
                    "id": 2,
                    "event": "labeled",
                    "label": {"name": "factory:paused"},
                    "actor": {"login": "lucusc"},
                    "created_at": "2026-12-26T20:00:00Z",
                },
                {
                    "id": 1,
                    "event": "labeled",
                    "label": {"name": "factory:active"},
                    "actor": {"login": "other"},
                    "created_at": "2026-12-26T19:00:00Z",
                },
            ]

    latest = last_label_event(EventClient(), 99, {"factory:active", "factory:paused"})
    assert latest is not None
    assert latest["id"] == 2
