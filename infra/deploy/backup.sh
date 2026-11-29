#!/bin/sh
# Nightly database dump, kept for 7 days on the server's own disk (run from cron).
set -eu

cd "$(dirname "$0")"
mkdir -p backups
OUT="backups/careerpilot-$(date -u +%Y%m%d-%H%M%S).sql.gz"

docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U postgres -d careerpilot --no-owner | gzip > "$OUT.tmp"
mv "$OUT.tmp" "$OUT"

find backups -name 'careerpilot-*.sql.gz' -mtime +7 -delete
echo "backup: wrote $OUT"
