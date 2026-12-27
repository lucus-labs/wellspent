from typing import Any, Protocol

import psycopg
from psycopg.rows import dict_row


class DatabaseSettings(Protocol):
    """The one setting a connection needs, so this module does not import auth."""

    @property
    def database_url(self) -> str: ...


def db_connect(settings: DatabaseSettings) -> Any:
    return psycopg.connect(settings.database_url, row_factory=dict_row)
