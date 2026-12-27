# Wellspent software factory

## Mission and authority

The factory may work only on maintainer-approved, same-repository work items and
may propose changes as pull requests from feature branches. Agents must not
push directly to `main` or merge pull requests. The factory does not release,
deploy, perform financial actions, or access secrets. An admitted item reserves
the single work slot; a maintainer must assign the coding agent manually.

The machine-readable policy is
[`.github/agentic-policy.json`](../.github/agentic-policy.json). The executable
admission and pull-request checks are in
[`scripts/factory_policy.py`](../scripts/factory_policy.py).

## Scope and ticket format

The global allowlist is `web/src/**`, `api/**`, `engine/**`, `docs/**`, and
`tests/**`, and `src/web/**`, `src/api/**`, `src/engine/**`, `src/taxdata/**`. The work-item paths must be narrower than both the global allowlist
and its approved parent goal. Changes to `.github/**`, `scripts/**`,
`taxdata/**`, `deploy/**`, dependency manifests/lockfiles, secrets, and runtime
configuration are excluded from autonomous assignments.

Use the existing **Bounded autonomous goal** form for the approved scope and
budget. Use **Agent work item** for each bounded assignment and link it to an
open, approved goal. A repository maintainer applies `factory:goal-approved`
to a goal and `factory:approved` to a work item. Blank issue intake is disabled.

## Custom agents

Workspace roles live in [`.github/agents/`](../.github/agents/): planner,
implementer, QA, reviewer, and security reviewer. The planner and reviewers
have read/search tools; QA additionally has execution for validation commands.
Only the implementer receives an explicit edit tool. These roles route work
and produce evidence, while the admission workflow and machine policy remain
the authority for assignment and path scope.

## Admission, limits, and pause

The only factory control is the single issue labeled `factory-control`. It must
have exactly one of `factory:active`, `factory:shadow`, or `factory:paused`.
Missing, duplicate, malformed, or non-active state pauses new admission. Only a
maintainer in the trusted `maintainer_logins` policy list may activate or
approve a goal/work item. The list currently reflects the repository's sole
admin/maintain collaborator; keep it synchronized with GitHub repository access.

Each successful admission permanently marks the work item `factory:admitted`
and reserves it with `factory:in-progress`; a work item cannot be admitted
twice. The controller serializes admission and fails closed if another open
work item holds the slot. Admissions are limited by both the approved goal's
budget and five admission attempts per UTC calendar day. Failed or canceled
attempts consume the daily ceiling, and incomplete GitHub run history denies
admission. Remove the in-progress label only after the agent has stopped and
the maintainer has closed or explicitly returned the assignment. A pause
prevents new admissions; it does not terminate already-running work.

No separate cloud/API spend is authorized. Repository code can enforce
assignment counts, but cannot prove a hard dollar cap for Copilot/model usage
without trusted provider billing telemetry. Such spend must be reported as
unverified, not zero.

## Validation and pull requests

Every implementation pull request must pass the factory scope check and
repository CI. The required full validation baseline is:

```sh
./scripts/build.sh
.venv/bin/python -m pytest tests -q
```

Tickets must also name a focused check, and the admission validator rejects a
work item without both the clean-clone build and an additional check. CI runs
the clean-clone build and the complete existing test suites. Missing, skipped,
failed, or incomplete evidence is not success. Proxy/deployment changes are outside
the autonomous path allowlist and require a separately approved human change.

## Permission boundary and known platform limitation

Repository Actions tokens default to read-only and cannot approve pull requests.
The admission workflow receives only the issue-write permission needed to
reserve its work item; it does not receive contents or pull-request write
access. It does not dispatch an agent.

The current private-repository plan rejects branch-protection/ruleset API access
(HTTP 403). `main_branch_protection_required` and
`main_branch_protection_confirmed` are both `false`: the absence of protection
does not itself block admission. This is an explicit risk acceptance, not
protection against direct pushes or merges. The read-only workflow token limits
workflow permissions, but does not restrict a manually assigned agent's local
Git credentials. Agent instructions and PR checks cannot prevent a direct push
or an unchecked merge. Keep repository write/triage access limited to trusted
maintainers and manually verify PR reviews and checks before a maintainer merges.
The control issue remains the pause switch.

When available, enable a `main` ruleset that requires pull requests and these
checks: **Factory clean-clone build**,
**Factory path and ticket policy**, **Lint and type check**, **Tests and
Compose**, **Build container images**, **Dependency scan**, and **Secret
scan**. The protected rule must prohibit force pushes and deletion and give
automation no bypass. After verifying the rule, a maintainer can set both
protection fields to `true` to restore the admission gate. The scope checker
rejects out-of-scope pull requests, but is a mandatory merge gate only when
required checks are protected.
