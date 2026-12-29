"""Database access. Features may use only the names listed in __all__."""

from app.modules.database.shared import DatabaseError, run_query

__all__ = ["DatabaseError", "run_query"]
