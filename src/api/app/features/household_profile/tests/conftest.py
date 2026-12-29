"""Reuse the sign-in tests' temporary database, client and identity provider."""

from app.modules.auth.tests.test_auth import auth_env, database_url, identity_provider

__all__ = ["auth_env", "database_url", "identity_provider"]
