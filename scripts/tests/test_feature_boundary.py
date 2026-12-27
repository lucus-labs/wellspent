from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI

from scripts.check_feature_boundary import check, main, route_problems

FEATURE = "src/api/app/features/debts/routes.py"
SCREEN = "src/web/src/features/debts/DebtsScreen.vue"


def problems(root: Path, files: dict[str, str]) -> list[str]:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return check(root)


def test_this_repository_passes() -> None:
    assert main() == 0


@pytest.mark.parametrize(
    "line",
    [
        "from app.config import config_value",
        "from app.features.shared import money",
        "from . import service",
        "from ..shared import money",
        "from app.modules.database import connection",
        "from ...modules.database import connection",
        "from wellspent_engine import project",
    ],
)
def test_feature_may_import_what_is_shared(tmp_path: Path, line: str) -> None:
    files = {
        FEATURE: line,
        "src/api/app/modules/database/__init__.py": '__all__ = ["connection"]',
    }
    assert problems(tmp_path, files) == []


@pytest.mark.parametrize(
    "line",
    [
        "from app.modules.database import secret",
        "from app.modules.database.pool import connection",
        "from app.modules import database",
        "from app.modules.database import *",
        "import app.modules.database",
        "from ...modules.database.pool import connection",
        "from app.main import app",
        "from app import main",
        "import app",
        "import psycopg",
        "import importlib",
        "__import__('app.main')",
        "from app.features.debts.tests.fakes import data",
        "def later():\n    from app.modules.database import secret",
    ],
)
def test_feature_may_not_reach_further(tmp_path: Path, line: str) -> None:
    files = {
        FEATURE: line,
        "src/api/app/modules/database/__init__.py": '__all__ = ["connection"]',
    }
    assert len(problems(tmp_path, files)) == 1


def test_feature_tests_may_use_the_whole_app(tmp_path: Path) -> None:
    files = {"src/api/app/features/debts/tests/test_x.py": "from app.main import app"}
    assert problems(tmp_path, files) == []


@pytest.mark.parametrize(
    "line", ["from app.features import debts", "from ...features.debts import x"]
)
def test_module_may_not_import_features(tmp_path: Path, line: str) -> None:
    files = {"src/api/app/modules/auth/auth.py": line}
    assert len(problems(tmp_path, files)) == 1


def test_links_are_rejected(tmp_path: Path) -> None:
    folder = tmp_path / "src/api/app/features"
    folder.mkdir(parents=True)
    (folder / "auth").symlink_to("../modules/auth")
    assert len(check(tmp_path)) == 1


def test_normal_feature_routes_are_allowed() -> None:
    router = APIRouter(prefix="/api/debts")
    router.get("/{debt_id}")(lambda debt_id: debt_id)
    router.get("/admin")(lambda: None)
    assert list(route_problems([router])) == []


@pytest.mark.parametrize(
    "path",
    [
        "/api/auth/login",
        "/api/admin/users",
        "/api/Admin/users",
        "/api/{section}/users",
        "/api/ad{rest}",
        "/{anything:path}",
        "/debts",
        "/api",
    ],
)
def test_reserved_and_catch_all_routes_are_rejected(path: str) -> None:
    router = APIRouter()
    router.get(path)(lambda: None)
    assert len(list(route_problems([router]))) == 1


def test_nested_prefixes_cannot_hide_an_admin_route() -> None:
    inner = APIRouter()
    inner.get("/users")(lambda: None)
    outer = APIRouter(prefix="/api")
    outer.include_router(inner, prefix="/admin")
    assert list(route_problems([outer])) == [
        "feature route /api/admin/users: /api/admin belongs to modules/auth"
    ]


def test_websockets_and_mounted_apps_are_rejected() -> None:
    async def socket(websocket) -> None: ...

    inner = APIRouter()
    inner.websocket("/live")(socket)
    nested = APIRouter(prefix="/api/debts")
    nested.include_router(inner)
    mounted = APIRouter()
    mounted.mount("/api/debts", FastAPI())
    hosted = APIRouter()
    hosted.host("example.com", FastAPI())
    assert len(list(route_problems([nested]))) == 1
    assert len(list(route_problems([mounted]))) == 1
    assert len(list(route_problems([hosted]))) == 1


@pytest.mark.parametrize(
    "line",
    [
        "import { getJson } from '@/modules/auth'",
        "import { getJson } from '../../modules/auth/index.js'",
        "import { Button } from '@/components/ui/button'",
        "import Row from './DebtRow.vue'",
        "const Chart = () => import('./DebtChart.vue')",
        "const all = import.meta.glob('./charts/*.vue')",
    ],
)
def test_screen_may_import_what_is_shared(tmp_path: Path, line: str) -> None:
    text = f"<script setup>\n{line}\n</script>"
    assert problems(tmp_path, {SCREEN: text}) == []


@pytest.mark.parametrize(
    "line",
    [
        "import AdminView from '@/modules/auth/AdminView.vue'",
        'import AdminView from "../../modules/auth/AdminView.vue"',
        "import x from '@/features/../modules/auth/authClient.js'",
        "import x from '/src/modules/auth/authClient.js'",
        "import {\n  x,\n} from '@/modules/auth/authClient.js'",
        "export * from '@/modules/auth/authClient.js'",
        "const x = import('@/modules/auth/authClient.js')",
        "const x = import(`@/modules/${name}`)",
        "const x = import(name)",
        "const x = import.meta.glob('../../modules/**/*.js')",
        "const x = import.meta.glob('../../*/auth/*.js')",
        "import x from '../../../src/modules/auth/authClient.js'",
    ],
)
def test_screen_may_not_reach_into_modules(tmp_path: Path, line: str) -> None:
    text = f"<script setup>\n{line}\n</script>"
    assert len(problems(tmp_path, {SCREEN: text})) == 1


def test_styles_cannot_pass_module_internals_on(tmp_path: Path) -> None:
    line = "export * from '@/modules/auth/authClient.js'"
    assert len(problems(tmp_path, {"src/web/src/styles/bridge.js": line})) == 1


def test_web_module_may_not_import_features(tmp_path: Path) -> None:
    files = {
        "src/web/src/modules/auth/x.js": "import { screens } from '@/features'",
        "src/web/src/modules/auth/x.test.js": "import { screens } from '@/features'",
    }
    assert problems(tmp_path, files) == [
        "src/web/src/modules/auth/x.js:1: modules cannot import features"
    ]
