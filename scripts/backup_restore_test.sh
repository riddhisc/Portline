#!/usr/bin/env bash
# Backup and restore rehearsal for the Portline PostgreSQL database.
#   SRC_URL   libpq URL of the database to back up   (e.g. postgresql://user:pw@host:5432/portline)
#   SCRATCH_URL  libpq URL of an EMPTY database to restore into (never the source)
# Compares per-table row counts and the alembic revision between source and restore. Exit 0 = match.
set -euo pipefail
: "${SRC_URL:?set SRC_URL}" "${SCRATCH_URL:?set SCRATCH_URL}"
[ "$SRC_URL" != "$SCRATCH_URL" ] || { echo "SCRATCH_URL must differ from SRC_URL" >&2; exit 2; }
DUMP="$(mktemp -t portline-backup-XXXXXX.dump)"
trap 'rm -f "$DUMP"' EXIT
pg_dump --format=custom --no-owner --file="$DUMP" "$SRC_URL"
pg_restore --no-owner --exit-on-error --dbname="$SCRATCH_URL" "$DUMP"
counts() {
  psql -At "$1" -c "select format('select %L, count(*) from %I', tablename, tablename) from pg_tables where schemaname='public' order by tablename" \
    | while read -r q; do psql -At "$1" -c "$q"; done
}
A="$(counts "$SRC_URL")"; B="$(counts "$SCRATCH_URL")"
RA="$(psql -At "$SRC_URL" -c 'select version_num from alembic_version')"
RB="$(psql -At "$SCRATCH_URL" -c 'select version_num from alembic_version')"
echo "$A" > /dev/null
if [ "$A" = "$B" ] && [ "$RA" = "$RB" ]; then
  echo "RESTORE OK: revision $RA, $(echo "$A" | wc -l) tables identical row counts"
else
  echo "RESTORE MISMATCH" >&2; diff <(echo "$A") <(echo "$B") >&2 || true; exit 1
fi
