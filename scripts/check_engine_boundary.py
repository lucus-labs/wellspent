"""Fail when the pure engine package imports web or database dependencies."""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "src" / "engine"

FORBIDDEN_ROOT_MODULES = {
    "alembic",
    "asyncpg",
    "django",
    "fastapi",
    "flask",
    "psycopg",
    "psycopg2",
    "sqlalchemy",
    "sqlite3",
    "starlette",
}


def main() -> int:
    violations: list[str] = []

    for path in sorted(ENGINE.rglob("*.py")):
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue

            for name in names:
                root_module = name.split(".", 1)[0]
                if root_module in FORBIDDEN_ROOT_MODULES:
                    line = getattr(node, "lineno", 1)
                    violations.append(f"{path.relative_to(ROOT)}:{line}: {name}")

    if violations:
        print("Engine boundary violations:")
        print("\n".join(f"- {violation}" for violation in violations))
        return 1

    print("Engine boundary check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
