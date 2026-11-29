#!/bin/sh
# Run by the postgres image on the first start with an empty pgdata volume, over the local socket as the superuser.
set -e

if [ -z "$DATABASE_PASSWORD" ]; then
  echo "db-init: DATABASE_PASSWORD is empty, set it in .env" >&2
  exit 1
fi

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v pw="$DATABASE_PASSWORD" <<'SQL'
-- Security: never SUPERUSER. A restore runs a backup's SQL as this role.
CREATE ROLE jaitool LOGIN PASSWORD :'pw' CREATEDB;
ALTER DATABASE jaitool OWNER TO jaitool;

-- Security: the superuser keeps the local socket only, so it has no password to leak or guess.
ALTER ROLE CURRENT_USER PASSWORD NULL;
SQL
