"""Fail when open feature code reaches past what a guarded module shares.

This catches mistakes in review-light code. It is not a sandbox: it does not try
to stop code that hides what it is doing.
"""

from __future__ import annotations

import ast
import posixpath
import re
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute, iter_route_contexts

ROOT = Path(__file__).resolve().parents[1]
API = "src/api/app"
WEB = "src/web/src"

RESERVED_PATHS = ("auth", "admin")
INDIRECT_IMPORTS = {"importlib", "runpy"}
DATABASE_PACKAGES = {"alembic", "asyncpg", "psycopg", "psycopg2", "sqlalchemy"}

WEB_SOURCES = {".css", ".js", ".mjs", ".ts", ".vue"}
WEB_TEST = re.compile(r"\.(test|spec)\.(js|ts)$")
WEB_PATH = re.compile(r"""(["'`])((?:@/|\.\.?/|/src/)[^"'`\n]*)\1""")
WEB_COMPUTED_IMPORT = re.compile(r"""\bimport\s*\(\s*(?!["'`\s])""")


def check(root: Path) -> list[str]:
    return [
        *symlinks(root),
        *api_imports(root),
        *web_imports(root),
    ]


def symlinks(root: Path) -> Iterator[str]:
    """A link in an open folder would let guarded code change unnoticed."""
    folders = [f"{WEB}/{name}" for name in ("features", "components", "styles")]
    for folder in (f"{API}/features", *folders):
        for path in sorted((root / folder).rglob("*")):
            if path.is_symlink():
                yield f"{path.relative_to(root)}: links are not allowed here"


# API


def shared_names(root: Path, module: str) -> set[str]:
    """Return what a module lists in __all__."""
    package = root / API / "modules" / module / "__init__.py"
    if not package.is_file():
        return set()
    for node in ast.parse(package.read_text(encoding="utf-8")).body:
        targets: list[ast.expr] = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
            return set(ast.literal_eval(node.value))  # type: ignore[attr-defined]
    return set()


def imported_names(path: Path, package: list[str]) -> Iterator[tuple[int, str]]:
    """Yield the full dotted name of everything a file imports."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            source = ".".join([*base, *([node.module] if node.module else [])])
            for alias in node.names:
                yield node.lineno, f"{source}.{alias.name}"
        elif isinstance(node, ast.Name) and node.id == "__import__":
            yield node.lineno, "importlib"


def feature_import_problem(root: Path, name: str) -> str | None:
    parts = name.split(".")
    if parts[0] in INDIRECT_IMPORTS:
        return "import by name directly, so this check can see it"
    if parts[0] in DATABASE_PACKAGES:
        return "features reach the database through a module that shares it"
    if parts[0] != "app":
        return None
    if "tests" in parts:
        return f"{name} is test code"
    if parts[1:2] == ["features"] or parts[1:2] == ["config"]:
        return None
    if parts[1:2] == ["modules"] and len(parts) == 4:
        if parts[3] in shared_names(root, parts[2]):
            return None
        return f"{parts[3]} is not shared by app.modules.{parts[2]} (__all__)"
    return f"features cannot import {name}"


def api_imports(root: Path) -> Iterator[str]:
    app = root / API
    for path in sorted(app.rglob("*.py")):
        relative = path.relative_to(app)
        area = relative.parts[0]
        if area not in {"features", "modules"}:
            continue
        if area == "features" and "tests" in relative.parts:
            continue
        package = ["app", *relative.parent.parts]
        for line, name in imported_names(path, package):
            problem = None
            if area == "features":
                problem = feature_import_problem(root, name)
            elif name.split(".")[:2] == ["app", "features"]:
                problem = "modules cannot import features"
            if problem:
                yield f"{path.relative_to(root)}:{line}: {problem}"


def route_problems(routers: Iterable[APIRouter]) -> Iterator[str]:
    """Check final paths, so a prefix set anywhere is taken into account."""
    for router in routers:
        app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        app.include_router(router)
        for context in iter_route_contexts(app.routes):
            path = context.path or "(no path)"
            if not isinstance(context.original_route, APIRoute):
                yield (
                    f"feature route {path}: only plain HTTP routes are allowed, "
                    "because the sign-in check does not cover anything else"
                )
                continue
            first, _, rest = path.lstrip("/").partition("/")
            name = rest.partition("/")[0]
            if first != "api" or not path.startswith("/api/") or not name:
                yield f"feature route {path}: must start with /api/<feature>"
            elif "{" in name:
                yield (
                    f"feature route {path}: the part after /api/ must be a fixed "
                    "name, or it could match sign-in or admin paths"
                )
            elif name.lower() in RESERVED_PATHS:
                yield f"feature route {path}: /api/{name} belongs to modules/auth"


# Web


def web_imports(root: Path) -> Iterator[str]:
    web = root / WEB
    for path in sorted(web.rglob("*")):
        relative = path.relative_to(web).as_posix()
        area = relative.partition("/")[0]
        if (
            area not in {"features", "components", "styles", "modules"}
            or path.suffix not in WEB_SOURCES
            or WEB_TEST.search(relative)
            or not path.is_file()
        ):
            continue
        text = path.read_text(encoding="utf-8")
        found = [
            (match.start(), web_path_problem(area, relative, match[2]))
            for match in WEB_PATH.finditer(text)
        ]
        found += [
            (match.start(), "write import() paths out in full")
            for match in WEB_COMPUTED_IMPORT.finditer(text)
        ]
        for position, problem in sorted(found, key=lambda item: item[0]):
            if problem:
                line = text.count("\n", 0, position) + 1
                yield f"{path.relative_to(root)}:{line}: {problem}"


def web_path_problem(area: str, source: str, target: str) -> str | None:
    """Check any quoted path, which covers import, export, import() and glob."""
    if target.startswith("@/"):
        joined = target[2:]
    elif target.startswith("/src/"):
        joined = target[5:]
    else:
        joined = posixpath.join(posixpath.dirname(source), target)
    resolved = posixpath.normpath(joined.partition("?")[0])
    parts = resolved.split("/")

    if parts[0] == "..":
        return f"{target} leaves the src folder"
    if area == "modules":
        if parts[0] == "features":
            return "modules cannot import features"
        return None
    if re.search(r"[*{$]", parts[0]):
        return f"{target} could match a guarded module"
    if parts[0] != "modules":
        return None
    if re.search(r"[*{$]", resolved):
        return f"{target} could match a file the module does not share"
    if len(parts) == 2 or (len(parts) == 3 and parts[2] in {"index", "index.js"}):
        return None
    module = "/".join(parts[:2])
    return f"import from @/{module}, not {target}"


def main() -> int:
    from app.features import FEATURE_ROUTERS

    violations = [*check(ROOT), *route_problems(FEATURE_ROUTERS)]
    if violations:
        print("Feature boundary violations:")
        print("\n".join(f"- {violation}" for violation in violations))
        return 1

    print("Feature boundary check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
