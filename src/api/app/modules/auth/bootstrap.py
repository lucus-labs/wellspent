import argparse
import getpass
import json
import os
from pathlib import Path
from uuid import uuid4

from app.config import config_value, public_base_path
from app.modules.auth.security import (
    build_settings,
    canonical_username,
    hash_password,
)
from app.modules.database.connection import db_connect


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision the first administrator")
    parser.add_argument("method", choices=("local", "oidc"))
    args = parser.parse_args()
    public_url = config_value("PUBLIC_BASE_URL", "http://localhost:8000") or ""
    settings = build_settings(config_value, public_url, public_base_path(public_url))
    if args.method == "local":
        if not settings.local_enabled:
            parser.error("Local authentication is not enabled")
        username = input("Administrator username: ")
        password = getpass.getpass("Administrator password: ")
        if password != getpass.getpass("Confirm administrator password: "):
            parser.error("Passwords do not match")
        try:
            password_hash = hash_password(password, (username,))
        except ValueError as exc:
            parser.error(str(exc))
        identity = None
    else:
        if not settings.oidc_enabled:
            parser.error("OIDC authentication is not enabled")
        path = os.getenv("OIDC_BOOTSTRAP_FILE")
        if not path:
            parser.error("OIDC_BOOTSTRAP_FILE must reference a mounted secret")
        identity = json.loads(Path(path).read_text(encoding="utf-8"))
        if (
            not isinstance(identity, dict)
            or identity.get("issuer") != settings.oidc_issuer
            or not isinstance(identity.get("subject"), str)
            or not identity["subject"]
            or not isinstance(identity.get("username"), str)
        ):
            parser.error("Invalid OIDC bootstrap secret")
        username = identity["username"]
        password_hash = None
    try:
        username = canonical_username(username)
    except ValueError as exc:
        parser.error(str(exc))

    household_id = uuid4()
    user_id = uuid4()
    with db_connect(settings) as connection:
        connection.execute("SELECT pg_advisory_xact_lock(750395811)")
        if connection.execute("SELECT 1 FROM auth_bootstrap WHERE id = 1").fetchone():
            raise RuntimeError("Administrator bootstrap has already been completed")
        connection.execute(
            "INSERT INTO household (id, name) VALUES (%s, %s)",
            (household_id, "Household"),
        )
        connection.execute(
            """INSERT INTO app_user
               (id, username, password_hash, is_admin, household_id)
               VALUES (%s, %s, %s, true, %s)""",
            (user_id, username, password_hash, household_id),
        )
        if identity:
            connection.execute(
                "INSERT INTO oidc_identity (issuer, subject, user_id) VALUES (%s, %s, %s)",
                (identity["issuer"], identity["subject"], user_id),
            )
        connection.execute("INSERT INTO auth_bootstrap (id) VALUES (1)")
    print("Administrator provisioned. Remove any bootstrap secret mount.")


if __name__ == "__main__":
    main()
