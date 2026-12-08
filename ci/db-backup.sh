#!/usr/bin/env bash
set -euo pipefail

container=${1:?Usage: bash ci/db-backup.sh CONTAINER REVISION}
revision=${2:?Set the current Alembic revision}
[[ "$revision" =~ ^[a-z0-9_]{1,32}$ ]]
umask 077
backup_dir="$HOME/.local/state/mini-wishlist/backups"
mkdir -p -m 700 -- "$backup_dir"
temporary=$(mktemp "$backup_dir/.archive-XXXXXX")
trap 'rm -f -- "$temporary"' EXIT

docker exec "$container" sh -ec '
  pg_dump --format=custom --no-owner --no-privileges \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB"
' > "$temporary"

docker exec -i "$container" pg_restore --list < "$temporary" | grep 'TABLE DATA' >&2
docker exec -i "$container" pg_restore --no-owner --no-privileges --file=/dev/null < "$temporary"

name="mini-wishlist-${revision}-$(date -u +%Y%m%dT%H%M%SZ)-$$.dump"
archive="$backup_dir/$name"
mv -T -- "$temporary" "$archive"
printf 'Backup verified: %s (%s bytes)\n' "$name" "$(wc -c < "$archive")" >&2
sha256sum -- "$archive" >&2
printf '%s\n' "$archive"
