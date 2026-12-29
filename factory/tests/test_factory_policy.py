import pytest

from factory.policy import NEVER, Change, Policy, folders_in

POLICY = Policy.load()


def tier(path: str, status: str = "modified", old: str | None = None) -> int:
    return POLICY.tier_of(Change(path, status, old))


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("docs/project-plan.md", 0),
        ("docs/research/moneymatter-research.md", 0),
        ("src/api/app/features/debts/routes.py", 1),
        ("src/api/app/features/__init__.py", 1),
        ("src/web/src/features/index.js", 1),
        ("src/web/src/components/ui/button/Button.vue", 1),
        ("src/web/src/styles/style.css", 1),
        ("tests/test_household.py", 1),
        ("docs/.gitattributes", 2),
        ("src/api/app/modules/auth/access.py", 2),
        ("src/api/app/main.py", 2),
        ("src/web/src/App.vue", 2),
        ("src/engine/__init__.py", 2),
        ("deploy/docker-compose.yml", 2),
        (".github/workflows/ci.yml", 2),
        (".github/workflows/factory-recheck.yml", 2),
        (".env.example", 2),
        ("README.md", 0),
        ("deploy/README.md", 0),
        ("tests/README.md", 0),
        ("src/api/app/modules/auth/README.md", 0),
        ("deploy/README.md.sh", 2),
        ("deploy/OLD-README.md", 2),
        ("deploy/README.md/run.sh", 2),
        ("factory/README.md", 3),
        ("factory/policy.json", 3),
        ("factory/tests/test_factory_gate.py", 3),
        (".github/workflows/factory-gate.yml", 3),
        (".github/workflows/factory-merge.yml", 3),
    ],
)
def test_each_tier(path: str, expected: int) -> None:
    assert tier(path) == expected


@pytest.mark.parametrize(
    "path",
    [
        "new-folder/anything.py",
        "src/api/app/modules/debts/routes.py",
        "src/api/app/featuresX/routes.py",
        "src/worker/features/job.py",
        "docs.md",
    ],
)
def test_unlisted_folders_are_guarded(path: str) -> None:
    assert tier(path, "added") == 2


@pytest.mark.parametrize(
    "path",
    [
        "src/web/src/features/debts/package.json",
        "src/api/app/features/debts/requirements-dev.txt",
        "src/api/app/features/debts/Dockerfile",
        "docs/AGENTS.md",
        ".github/README.md",
        ".agents/skills/x/README.md",
        "tests/reference/README.md",
        "docs/.github/copilot-instructions.md",
        "tests/reference/household-1.json",
        "tests/reference/test_household.py",
        "tests/.agents/skills/x/SKILL.md",
    ],
)
@pytest.mark.parametrize("status", ["added", "modified", "removed"])
def test_guarded_files_stay_guarded_inside_open_folders(path: str, status: str) -> None:
    assert tier(path, status) == 2


def test_unusual_capital_letters_never_loosen_a_rule() -> None:
    # On a Mac these are the same files as the lower-case ones.
    assert tier("Factory/policy.json") == 3
    assert tier("docs/agents.md") == 2
    assert tier("docs/Household.XLSX", "added") == NEVER
    assert tier("docs/budget.numbers", "added") == NEVER
    assert tier("Docs/plan.md") == 2


@pytest.mark.parametrize(
    "path",
    [
        "src/api/app/modules/auth/tests/test_lockout.py",
        "src/engine/tests/benefits/test_oas.py",
        "scripts/tests/test_new_check.py",
        "src/web/src/modules/auth/Admin.test.js",
    ],
)
def test_only_new_test_files_are_open(path: str) -> None:
    assert tier(path, "added") == 0
    assert tier(path, "modified") == 2
    assert tier(path, "removed") == 2
    assert tier(path, "renamed", "docs/example.py") == 2


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        # Alembic runs any Python file in this folder.
        ("src/api/app/modules/migrations/versions/test_005.py", 2),
        ("src/api/app/modules/auth/tests/conftest.py", 2),
        ("src/api/app/modules/auth/tests/__init__.py", 2),
        ("factory/tests/test_more.py", 3),
        (".github/tests/test_more.py", 2),
    ],
)
def test_new_files_that_only_look_like_tests(path: str, expected: int) -> None:
    assert tier(path, "added") == expected


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        (
            "src/api/app/modules/auth/security.py",
            "src/api/app/features/debts/security.py",
            2,
        ),
        ("factory/gate.py", "docs/gate.py", 3),
        (".github/workflows/factory-gate.yml", "docs/gate.yml", 3),
        ("docs/a.md", "src/web/src/features/a.md", 1),
        (".env", "docs/notes.md", NEVER),
    ],
)
def test_moves_count_both_ends_in_both_directions(
    first: str, second: str, expected: int
) -> None:
    assert tier(second, "renamed", first) == expected
    assert tier(first, "renamed", second) == expected


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        "deploy/.env.production",
        "docs/.env",
        "deploy/secrets/postgres",
        "docs/oidc.secret",
        "docs/budget.xlsx",
        "tests/bank.ofx",
        "src/api/app/features/debts/data/household.json",
        "src/web/.env.example",
    ],
)
def test_secrets_and_personal_data_are_never_allowed(path: str) -> None:
    assert tier(path, "added") == NEVER


def test_a_secret_can_be_deleted_under_the_folders_own_rules() -> None:
    assert tier("docs/budget.xlsx", "removed") == 0
    assert tier(".env", "removed") == 2
    assert tier("factory/x.key", "removed") == 3


@pytest.mark.parametrize(
    ("folder", "expected"),
    [
        ("docs", 0),
        ("src/web/src/features/debts", 1),
        ("src/api/app/features", 1),
        ("src/api/app/features/debts/package.json", 2),
        ("src/api/app", 2),
        ("src", 2),
        ("tests/reference", 2),
        ("factory", 3),
        ("docs/.github", 2),
        ("README.md", 0),
        ("deploy/README.md", 0),
        (".github/README.md", 2),
        ("factory/README.md", 3),
    ],
)
def test_planned_folders(folder: str, expected: int) -> None:
    assert POLICY.tier_of_folder(folder) == expected


def test_folders_are_read_from_the_form() -> None:
    body = (
        "### User need\r\n\r\ndocs/not-this\r\n\r\n### Folders\r\n\r\n"
        "- `src/api/app/features/debts/**`\r\nsrc/web/src/features/debts/\r\n\r\n"
        "### Tests\r\n\r\ndocs"
    )
    assert folders_in(body) == [
        "src/api/app/features/debts",
        "src/web/src/features/debts",
    ]
    assert folders_in(None) == []


@pytest.mark.parametrize(
    ("path", "shown"),
    [
        ("THIRD_PARTY_NOTICES.md", True),
        (".agents/skills/vite/SKILL.md", True),
        ("src/web/package.json", True),
        ("src/web/Package.JSON", True),
        ("src/web/package-lock.json", False),
        ("src/engine/projection.py", False),
    ],
)
def test_when_the_third_party_check_is_shown(path: str, shown: bool) -> None:
    # Only Tier 2 pull requests show area checks.
    assert tier(path) == 2
    names = {area["name"] for area in POLICY.areas_for({path})}
    assert ("Third-party code" in names) == shown
