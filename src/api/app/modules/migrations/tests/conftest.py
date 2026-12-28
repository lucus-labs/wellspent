"""Share the temporary database with every migration test."""

from app.modules.migrations.tests.test_migration_data import database

__all__ = ["database"]
