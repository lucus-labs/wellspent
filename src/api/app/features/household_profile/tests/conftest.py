"""Reuse the sign-in tests' client and identity provider."""

from app.modules.auth.tests.test_auth import auth_env, identity_provider

__all__ = ["auth_env", "identity_provider"]
