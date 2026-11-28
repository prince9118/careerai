"""Operational commands.

    python -m app.cli bootstrap-db   # ensure the API's non-owner login role exists
    python -m app.cli seed-skills    # upsert the curated skills taxonomy
    python -m app.cli seed-demo      # idempotent demo companies, jobs and candidates

Run as the database owner (CP_MIGRATION_DATABASE_URL / CP_DB_OWNER_URL) before migrations.
"""

import sys

import psycopg
from psycopg import sql

from app.core.config import get_settings


def _owner_dsn() -> str:
    return get_settings().migration_database_url.replace(
        "postgresql+psycopg://", "postgresql://", 1
    )


def bootstrap_db() -> int:
    cfg = get_settings()
    role = cfg.db_app_login_role
    password = cfg.db_app_password.get_secret_value() if cfg.db_app_password else None

    with psycopg.connect(_owner_dsn(), autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
        (can_create,) = conn.execute(
            "SELECT rolcreaterole OR rolsuper FROM pg_roles WHERE rolname = current_user"
        ).fetchone() or (False,)

        if exists:
            if password and can_create:
                # Keep the role's password in sync with the platform-managed secret.
                conn.execute(
                    sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(password)
                    )
                )
            print(f"bootstrap-db: role {role} present")
            return 0

        if not password:
            print(
                f"bootstrap-db: role {role} missing and CP_DB_APP_PASSWORD is not set",
                file=sys.stderr,
            )
            return 1
        if not can_create:
            print(
                f"bootstrap-db: role {role} is missing and the owner account lacks CREATEROLE.\n"
                "Create a separate, non-owner database user through your provider, then set\n"
                "CP_DB_APP_LOGIN_ROLE and CP_DB_APP_PASSWORD to its credentials.",
                file=sys.stderr,
            )
            return 1
        conn.execute(
            sql.SQL(
                "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS"
            ).format(sql.Identifier(role), sql.Literal(password))
        )
        print(f"bootstrap-db: created role {role}")
        return 0


def seed_skills() -> int:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.modules.skills.service import seed_skills as seed

    engine = create_engine(get_settings().migration_database_url)
    with Session(engine) as db:
        n = seed(db)
    print(f"seed-skills: {n} curated skills upserted")
    return 0


def seed_demo() -> int:
    from app.seed import main as seed_main

    return seed_main(sys.argv[2:])


COMMANDS = {"bootstrap-db": bootstrap_db, "seed-skills": seed_skills, "seed-demo": seed_demo}


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in COMMANDS:
        print(f"usage: python -m app.cli [{'|'.join(COMMANDS)}]", file=sys.stderr)
        return 2
    return COMMANDS[argv[0]]()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
