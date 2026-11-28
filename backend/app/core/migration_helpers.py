"""Helpers shared by Alembic migrations."""

from app.core.config import get_settings


def app_login_role() -> str:
    """The API's non-owner database role, validated because it is interpolated into DDL."""
    role = get_settings().db_app_login_role
    if not role.replace("_", "").isalnum():
        raise ValueError(f"invalid role name: {role!r}")
    return role
