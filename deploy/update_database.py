"""Update the database before Wellspent starts, and say what went wrong if that fails.

An error can hold a row's values, in its own text, in the SQL or in what the update itself
printed. So the log gets only the messages below, never the error or anything else that was
written while the update ran.
"""

import os
import sys
import traceback
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from alembic.script.revision import ResolutionError

FOLDER = Path(__file__).resolve().parent
UPDATES = FOLDER / "app" / "modules" / "migrations" / "versions"

UNCHANGED = "The database hasn't changed."
NEWER = (
    "The database is newer than this version of Wellspent, because it has an update that "
    "this version doesn't. Use the version you had before, or a newer one."
)
NO_CONNECTION = (
    "Wellspent couldn't connect to the database, or lost the connection. Check the "
    "database settings, such as POSTGRES_PASSWORD or DATABASE_URL, and the database's log."
)
NOT_ONE_UPDATE = (
    "The database refused a change that didn't come from one update, so none can be "
    "named. That can happen when all the updates are saved."
)
NOT_READY = (
    "The update couldn't run. Check DATABASE_URL and DATABASE_URL_FILE, and any changes "
    "of your own to the updates."
)


def failed_update(error: BaseException) -> str | None:
    """Name the update that failed and the line in its file, from where the error was."""
    found = None
    for frame, line in traceback.walk_tb(error.__traceback__):
        file = Path(frame.f_code.co_filename)
        if file.parent == UPDATES:
            name = frame.f_globals.get("revision", file.stem)
            found = f"Update {name} failed at line {line} of {file.name}."
    return found


def explain(error: BaseException) -> list[str]:
    """Describe a failure without the error's own text, which can hold private values."""
    # SQLAlchemy keeps the error it got from PostgreSQL here.
    source = getattr(error, "orig", None) or error
    kind = f"Kind of error: {type(source).__name__}"
    details = []
    code = None
    if isinstance(source, psycopg.Error):
        code = source.sqlstate
        if code:
            kind += f" (PostgreSQL code {code})"
        details = [
            f"{label}: {name}"
            for label, name in (
                ("Table", source.diag.table_name),
                ("Column", source.diag.column_name),
                ("Rule", source.diag.constraint_name),
            )
            if name
        ]

    what = failed_update(error)
    if what is None:
        if isinstance(error.__cause__, ResolutionError):
            return [NEWER, UNCHANGED]
        if code:
            what = NOT_ONE_UPDATE
        elif isinstance(source, psycopg.OperationalError):
            # The connection may have gone while the updates were being saved, so this
            # doesn't say whether the database changed.
            return [NO_CONNECTION, kind]
        else:
            what = NOT_READY
    return [what, kind, *details, UNCHANGED]


def main() -> int:
    log = os.fdopen(os.dup(sys.stderr.fileno()), "w", encoding="utf-8")
    nowhere = os.open(os.devnull, os.O_WRONLY)
    for stream in (sys.stdout, sys.stderr):
        os.dup2(nowhere, stream.fileno())
    try:
        command.upgrade(Config(FOLDER / "alembic.ini"), "head")
    # An update can raise anything, even SystemExit, which would print its text.
    except BaseException as error:  # noqa: BLE001
        print("The database update failed.", *explain(error), sep="\n", file=log)
        return 1
    print("The database is up to date.", file=log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
