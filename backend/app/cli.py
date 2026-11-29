"""Operational commands.

    python -m app.cli bootstrap-db   # ensure the API's non-owner login role exists
    python -m app.cli seed-skills    # upsert the curated skills taxonomy
    python -m app.cli seed-demo      # idempotent demo companies, jobs and candidates
    python -m app.cli reembed        # refresh every candidate and job embedding
    python -m app.cli ai-spend       # provider spend against the budget
    python -m app.cli import-jobs --limit N   # one-time import from public careers pages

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


def reembed() -> int:
    """Refresh every embedding, e.g. after adding an OpenAI key or credit.

    Runs the normal embed tasks, so each candidate's AI consent and RLS still apply, and
    unchanged vectors from the right model are skipped by their content hash."""
    import asyncio

    from app.core.tasks import run_task
    from app.modules.matching import embedding  # noqa: F401  (registers the tasks)

    with psycopg.connect(_owner_dsn()) as conn:
        candidates = conn.execute("SELECT id, user_id FROM candidate_profiles").fetchall()
        jobs = conn.execute("SELECT id, company_id FROM jobs").fetchall()

    async def run() -> None:
        for cid, uid in candidates:
            await run_task("embed_candidate", candidate_id=cid, user_id=uid)
        for jid, coid in jobs:
            await run_task("embed_job", job_id=jid, company_id=coid)

    asyncio.run(run())
    print(f"reembed: checked {len(candidates)} candidates and {len(jobs)} jobs")
    return 0


def ai_spend() -> int:
    import asyncio

    from app.ai import budget

    cfg = get_settings()
    used = asyncio.run(budget.spent())
    print(
        f"ai-spend: ${used:.4f} of ${cfg.ai_budget_usd:.2f} "
        f"({budget.period_key()}, model {cfg.openai_chat_model})"
    )
    return 0


def import_jobs() -> int:
    """One-time import of real openings (see app/modules/jobs/importer.py). Refuses to run
    again after a successful import unless --force is given."""
    import asyncio

    from app.core.tasks import run_task
    from app.modules.jobs.importer import run_import
    from app.modules.matching import embedding  # noqa: F401  (registers the tasks)

    args = sys.argv[2:]
    limit = 100
    if "--limit" in args:
        limit = max(1, min(1000, int(args[args.index("--limit") + 1])))
    result = run_import(limit, force="--force" in args)
    if result.skipped_existing:
        print("import-jobs: already imported; the feature is off. Pass --force to run again.")
        return 0

    async def embed_all() -> None:
        for job_id, company_id in result.jobs:
            await run_task("embed_job", job_id=job_id, company_id=company_id)

    asyncio.run(embed_all())
    print(f"import-jobs: imported {len(result.jobs)} jobs from {result.companies} companies")
    return 0


COMMANDS = {
    "bootstrap-db": bootstrap_db,
    "seed-skills": seed_skills,
    "seed-demo": seed_demo,
    "reembed": reembed,
    "ai-spend": ai_spend,
    "import-jobs": import_jobs,
}


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in COMMANDS:
        print(f"usage: python -m app.cli [{'|'.join(COMMANDS)}]", file=sys.stderr)
        return 2
    return COMMANDS[argv[0]]()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
