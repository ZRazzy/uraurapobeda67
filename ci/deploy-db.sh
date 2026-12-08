#!/usr/bin/env bash
set -euo pipefail

environment=${1:?Set stage or prod}
case "$environment" in stage|prod) ;; *) exit 64 ;; esac

schema="$HOME/.local/bin/mini-wishlist-db-schema"
backup="$HOME/.local/bin/mini-wishlist-db-backup"
database=mini-wishlist-db-1
repository_file="$HOME/.config/mini-wishlist-$environment/repository"
request="${SSH_ORIGINAL_COMMAND:-}"

cd "$HOME/mini-wishlist"
exec 9>.stage-deploy.lock
flock -w 120 9

if [[ "$request" == schema-status ]]; then
  exec "$schema" status "$database"
fi

if [[ ! "$request" =~ ^deploy-db\ ([^[:space:]]+)\ ([a-z0-9_]{1,32})\ ([a-f0-9]{64})$ ]]; then
  printf 'Expected deploy-db <image@sha256:digest> <revision> <schema hash>\n' >&2
  exit 64
fi
image=${BASH_REMATCH[1]}
target_revision=${BASH_REMATCH[2]}
target_hash=${BASH_REMATCH[3]}
IFS= read -r repository < "$repository_file"
digest=${image#"$repository"@sha256:}
if [[ "$image" != "$repository"@sha256:* || ! "$digest" =~ ^[a-f0-9]{64}$ ]]; then
  printf 'Unexpected image repository or digest.\n' >&2
  exit 65
fi

export WISHLIST_IMAGE="$image"
compose=(docker compose --project-name mini-wishlist -f compose.yaml -f compose.stage.yaml)
read-image-file() {
  docker run --rm --network none --entrypoint cat "$image" "/app/$1"
}

"${compose[@]}" pull app
image_schema=$(read-image-file db/schema.sql | sha256sum)
if [[ "${image_schema%% *}" != "$target_hash" ]]; then
  printf 'The image schema differs from the verified reference.\n' >&2
  exit 1
fi

current=$("$schema" status "$database")
printf '%s before migration: %s\n' "$environment" "$current"
printf 'Verified reference: %s %s\n' "$target_revision" "$target_hash"
read -r current_revision current_hash <<< "$current"
if [[ "$current_revision" == "$target_revision" ]]; then
  [[ "$current_hash" == "$target_hash" ]] || {
    printf 'The current schema has drifted at revision %s.\n' "$current_revision" >&2
    exit 1
  }
  printf 'Schema already matches the reference.\n'
else
  baseline=$(read-image-file "db/baselines/$current_revision.sql" | sha256sum)
  if [[ "${baseline%% *}" != "$current_hash" ]]; then
    printf 'The pre-migration schema differs from baseline %s.\n' "$current_revision" >&2
    exit 1
  fi
  printf 'Baseline verified: %s\n' "$current_revision"
  "$backup" "$database" "$current_revision"
  "${compose[@]}" run --rm --no-deps app alembic upgrade "$target_revision"
fi

actual=$("$schema" status "$database")
if [[ "$actual" != "$target_revision $target_hash" ]]; then
  printf 'Unexpected schema after the migration: %s\n' "$actual" >&2
  exit 1
fi
printf '%s after migration: %s\n' "$environment" "$actual"
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 60 app
curl -fsS --retry 8 --retry-all-errors --retry-delay 2 --max-time 4 http://127.0.0.1:8000/health
printf '\n%s is running %s\n' "$environment" "$image"
