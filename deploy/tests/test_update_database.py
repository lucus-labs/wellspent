"""F5. A failed database update is explained in the app's log, without private values."""

import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]
UPDATES = Path("app/modules/migrations/versions")
PRIVATE = "made-up-private-value"
UNCHANGED = "The database hasn't changed."

WORKS = f"""
op.execute("CREATE TABLE pets (name text CONSTRAINT one_each UNIQUE, age int NOT NULL)")
op.execute("INSERT INTO pets VALUES ('{PRIVATE}', 3)")
"""
# How each update fails, and what the log says after the update's name and line.
FAILS = {
    "in the error's main text": (
        f"op.execute(\"SELECT '{PRIVATE}'::int\")",
        ["Kind of error: InvalidTextRepresentation (PostgreSQL code 22P02)"],
    ),
    "in the error's details": (
        f"op.execute(\"INSERT INTO pets VALUES ('{PRIVATE}', 4)\")",
        [
            "Kind of error: UniqueViolation (PostgreSQL code 23505)",
            "Table: pets",
            "Rule: one_each",
        ],
    ),
    "in the SQL's values": (
        (
            "op.get_bind().execute("
            'sa.text("INSERT INTO pets VALUES (:name, NULL)"), '
            f'{{"name": "{PRIVATE}"}})'
        ),
        [
            "Kind of error: NotNullViolation (PostgreSQL code 23502)",
            "Table: pets",
            "Column: age",
        ],
    ),
    "in the update's own error": (
        f'raise ValueError("{PRIVATE}")',
        ["Kind of error: ValueError"],
    ),
    "in an error that ends Python": (
        f'raise SystemExit("{PRIVATE}")',
        ["Kind of error: SystemExit"],
    ),
    "in an error that ends Python quietly": (
        "raise SystemExit(0)",
        ["Kind of error: SystemExit"],
    ),
    "in an error caused by another": (
        (
            f'try: int("{PRIVATE}")\n'
            f'except ValueError as error: raise RuntimeError("{PRIVATE}") from error'
        ),
        ["Kind of error: RuntimeError"],
    ),
    "in what the update wrote": (
        (
            f'print("{PRIVATE}")\nprint("{PRIVATE}", file=sys.stderr)\n'
            f'logging.getLogger("alembic").error("{PRIVATE}")\n'
            f'warnings.warn("{PRIVATE}")\nos.system("echo {PRIVATE} >&2")\n1 / 0'
        ),
        ["Kind of error: ZeroDivisionError"],
    ),
}


class Image:
    """The files that the image has, with made-up updates in place of the real ones."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        shutil.copy(ROOT / "deploy/update_database.py", folder)
        shutil.copy(ROOT / "src/api/alembic.ini", folder)
        (folder / UPDATES).mkdir(parents=True)
        shutil.copy(
            ROOT / "src/api" / UPDATES.parent / "env.py", folder / UPDATES / ".."
        )

    def add(self, number: int, code: str) -> None:
        lines = "".join(f"    {line}\n" for line in code.strip().splitlines())
        (self.folder / UPDATES / f"{number}_pets.py").write_text(
            "import logging, os, sys, warnings\n"
            "import sqlalchemy as sa\nfrom alembic import op\n"
            f"revision = '{number}'\n"
            f"down_revision = {str(number - 1) if number > 901 else None!r}\n"
            f"def upgrade():\n{lines}"
        )

    def update(self, **settings: str) -> tuple[int, list[str]]:
        kept = {
            name: os.environ[name]
            for name in ("PATH", "PGPASSFILE")
            if name in os.environ
        }
        result = subprocess.run(
            [sys.executable, "update_database.py"],
            cwd=self.folder,
            env={**kept, **settings},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        assert result.stdout == ""
        assert PRIVATE not in result.stderr
        return result.returncode, result.stderr.splitlines()


@pytest.fixture
def image(tmp_path: Path) -> Image:
    return Image(tmp_path)


@pytest.fixture
def database() -> Iterator[str]:
    server = os.getenv("TEST_DATABASE_URL")
    if not server:
        pytest.skip("Set TEST_DATABASE_URL to run the tests that need PostgreSQL")
    name = f"wellspent_test_{uuid4().hex}"
    with psycopg.connect(server, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        yield make_url(server).set(database=name).render_as_string(hide_password=False)
    finally:
        with psycopg.connect(server, autocommit=True) as connection:
            connection.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
            )


def ask(database: str, question: str) -> object:
    with psycopg.connect(database) as connection:
        row = connection.execute(question.encode()).fetchone()
    return row and row[0]


def has_pets(database: str) -> bool:
    return bool(ask(database, "SELECT to_regclass('pets') IS NOT NULL"))


def test_every_waiting_update_runs(image: Image, database: str) -> None:
    image.add(901, WORKS)
    image.add(902, "op.execute('ALTER TABLE pets ADD COLUMN colour text')")

    assert image.update(DATABASE_URL=database) == (0, ["The database is up to date."])
    assert ask(database, "SELECT version_num FROM alembic_version") == "902"
    # A restart finds nothing to do.
    assert image.update(DATABASE_URL=database) == (0, ["The database is up to date."])


@pytest.mark.parametrize("where", FAILS)
def test_a_failed_update_is_named_without_private_values(
    image: Image, database: str, where: str
) -> None:
    code, details = FAILS[where]
    image.add(901, WORKS)
    image.add(902, code)

    status, log = image.update(DATABASE_URL=database)

    assert status == 1
    # The code starts on line 7 of the file, and the last line of it is what fails.
    line = 6 + len(code.splitlines())
    assert log == [
        "The database update failed.",
        f"Update 902 failed at line {line} of 902_pets.py.",
        *details,
        UNCHANGED,
    ]
    assert not has_pets(database)


def test_an_error_when_the_updates_are_saved_names_the_rule(
    image: Image, database: str
) -> None:
    image.add(
        901,
        f"""
op.execute("CREATE TABLE pets (name text CONSTRAINT late UNIQUE DEFERRABLE INITIALLY DEFERRED)")
op.execute("INSERT INTO pets VALUES ('{PRIVATE}'), ('{PRIVATE}')")
""",
    )

    status, log = image.update(DATABASE_URL=database)

    assert status == 1
    assert "none can be named" in log[1]
    assert log[2:] == [
        "Kind of error: UniqueViolation (PostgreSQL code 23505)",
        "Table: pets",
        "Rule: late",
        UNCHANGED,
    ]
    assert not has_pets(database)


def test_a_newer_database_is_left_alone(image: Image, database: str) -> None:
    image.add(901, WORKS)
    image.add(902, "pass")
    assert image.update(DATABASE_URL=database)[0] == 0
    (image.folder / UPDATES / "902_pets.py").unlink()

    status, log = image.update(DATABASE_URL=database)

    assert status == 1
    assert log[1].startswith("The database is newer than this version of Wellspent")
    assert "Use the version you had before, or a newer one." in log[1]
    assert ask(database, "SELECT version_num FROM alembic_version") == "902"
    assert has_pets(database)


def test_a_wrong_password_says_what_to_check(image: Image, database: str) -> None:
    wrong = make_url(database).set(password=PRIVATE)

    status, log = image.update(DATABASE_URL=wrong.render_as_string(hide_password=False))

    assert status == 1
    assert log[1].startswith("Wellspent couldn't connect to the database")


def test_a_database_that_does_not_answer_says_what_to_check(image: Image) -> None:
    url = f"postgresql://wellspent:{PRIVATE}@127.0.0.1:1/wellspent"

    status, log = image.update(DATABASE_URL=url)

    assert status == 1
    assert log[1].startswith("Wellspent couldn't connect to the database")
    assert "the database settings" in log[1]
    assert "the database's log" in log[1]


@pytest.mark.parametrize(
    "settings",
    [
        {},
        {"DATABASE_URL_FILE": f"/{PRIVATE}"},
        {"DATABASE_URL": PRIVATE},
        {"DATABASE_URL": f"postgresql://wellspent:%({PRIVATE})s@db/wellspent"},
        {"DATABASE_URL": f"{PRIVATE}://wellspent@db/wellspent"},
        {"DATABASE_URL": f"postgresql://wellspent@db/wellspent?{PRIVATE}=1"},
    ],
)
def test_a_wrong_setting_says_what_to_check(
    image: Image, settings: dict[str, str]
) -> None:
    status, log = image.update(**settings)

    assert status == 1
    assert "DATABASE_URL" in log[1]


def test_a_broken_update_file_is_explained(image: Image, database: str) -> None:
    (image.folder / UPDATES / "901_pets.py").write_text(f"'{PRIVATE}' oops")

    status, log = image.update(DATABASE_URL=database)

    assert status == 1
    assert log[1].startswith("The update couldn't run.")
