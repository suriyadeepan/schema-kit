#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

dump_path="data/raw/azraq-schema.sql"
if [[ ! -f "$dump_path" ]]; then
  printf 'Azraq PostgreSQL dump not found: %s\n' "$dump_path" >&2
  exit 2
fi
dump_sha256="$(shasum -a 256 "$dump_path" | awk '{print $1}')"

docker-compose -f compose.yaml up -d postgres
docker-compose -f compose.yaml exec -T -e "AZRAQ_DUMP_SHA256=$dump_sha256" postgres sh -eu -s <<'CONTAINER'
  until pg_isready -U "$POSTGRES_USER" -d postgres >/dev/null 2>&1; do sleep 1; done
  db=azraq
  exists=$(psql -U "$POSTGRES_USER" -d postgres -Atqc "SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname = 'azraq')")
  if [ "$exists" = "t" ]; then
    count=$(psql -U "$POSTGRES_USER" -d "$db" -Atqc "SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog', 'information_schema')")
    if [ "$count" -gt 0 ]; then
      loaded_hash=$(psql -U "$POSTGRES_USER" -d postgres -Atqc "SELECT substring(shobj_description(oid, 'pg_database') from 24) FROM pg_database WHERE datname = 'azraq'")
      if [ "$loaded_hash" = "$AZRAQ_DUMP_SHA256" ]; then
        psql -U "$POSTGRES_USER" -d "$db" -Atqc "SHOW server_version"
        exit 0
      fi
      echo "Refusing to load over a non-empty database not verified against this dump" >&2
      exit 3
    fi
  else
    createdb -U "$POSTGRES_USER" "$db"
  fi
  if ! psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$db" -f /inputs/azraq-schema.sql >/dev/null 2>/tmp/schema-kit-load-error.log; then
    echo "Azraq schema dump load failed; detailed database output was withheld to avoid exposing row values" >&2
    exit 4
  fi
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -c "COMMENT ON DATABASE azraq IS 'schema_kit_dump_sha256=$AZRAQ_DUMP_SHA256'"
  psql -U "$POSTGRES_USER" -d "$db" -Atqc "SHOW server_version"
CONTAINER
