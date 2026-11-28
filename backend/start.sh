#!/bin/sh
# Production entrypoint: ensure the DB role, migrate, then serve.
# (Render's free plan has no pre-deploy hook, so this runs on container start;
# migrations are idempotent and transactional.)
set -e
python -m app.cli bootstrap-db
alembic upgrade head
python -m app.cli seed-skills
if [ "${CP_SEED_DEMO:-false}" = "true" ]; then python -m app.cli seed-demo; fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips '*'
