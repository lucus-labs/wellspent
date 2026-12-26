import os
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool


config = context.config


def database_url() -> str:
    file_name = os.getenv("DATABASE_URL_FILE")
    if file_name:
        try:
            return Path(file_name).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise RuntimeError(
                f"DATABASE_URL_FILE could not be read: {file_name}"
            ) from exc

    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL or DATABASE_URL_FILE is required")
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=database_url(),
        target_metadata=None,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = database_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=None)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
