#!/usr/bin/env bash
set -euo pipefail

mode=${1:?Usage: bash ci/db-schema.sh dump|revision|status CONTAINER}
container=${2:?Set the PostgreSQL container}

case "$mode" in
  dump)
    docker exec "$container" sh -ec '
      pg_dump --schema-only --schema=public --no-owner --no-privileges --no-comments \
        --username "$POSTGRES_USER" --dbname "$POSTGRES_DB"
    ' | awk '!/^--/ && !/^\\(un)?restrict[[:space:]]/ && !/^[[:space:]]*$/'
    ;;
  revision)
    docker exec "$container" sh -ec '
      psql -X -A -t --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
        -c "SELECT version_num FROM public.alembic_version"
    '
    ;;
  status)
    revision=$(bash "$0" revision "$container")
    [[ "$revision" =~ ^[a-z0-9_]{1,32}$ ]]
    digest=$(bash "$0" dump "$container" | sha256sum)
    printf '%s %s\n' "$revision" "${digest%% *}"
    ;;
  *)
    printf 'Unknown schema operation: %s\n' "$mode" >&2
    exit 64
    ;;
esac
