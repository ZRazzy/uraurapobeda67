#!/usr/bin/env bash
set -euo pipefail

if [[ ! ${SSH_ORIGINAL_COMMAND:-} =~ ^deploy\ ([^[:space:]]+)$ ]]; then
    printf 'Expected: deploy <approved-image>@sha256:<digest>\n' >&2
    exit 64
fi
image=${BASH_REMATCH[1]}
repository_file="$HOME/.config/mini-wishlist-stage/repository"
if [[ ! -s $repository_file ]]; then
    printf 'The Docker Hub repository for stage has not been configured.\n' >&2
    exit 78
fi
IFS= read -r repository < "$repository_file"
digest=${image#"$repository"@sha256:}
if [[ $image != "$repository"@sha256:* || ! $digest =~ ^[0-9a-f]{64}$ ]]; then
    printf 'Refusing image outside the configured repository or without an immutable digest.\n' >&2
    exit 65
fi

cd "$HOME/mini-wishlist"
exec 9>.stage-deploy.lock
flock -w 120 9
export WISHLIST_IMAGE="$image"
compose=(docker compose --project-name mini-wishlist -f compose.yaml -f compose.stage.yaml)
active_container=$("${compose[@]}" ps -q app)
previous_image=
if [[ -n $active_container ]]; then
    previous_image=$(docker inspect --format '{{.Config.Image}}' "$active_container")
fi

"${compose[@]}" pull app
if "${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 60 app &&
   curl -fsS --retry 8 --retry-all-errors --retry-delay 2 --max-time 4 http://127.0.0.1:8000/health; then
    printf '\nStage is running %s\n' "$image"
    exit 0
fi

if [[ -n $previous_image && $previous_image != "$image" ]]; then
    printf '\nDeployment failed. Restoring %s\n' "$previous_image" >&2
    WISHLIST_IMAGE="$previous_image" "${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 60 app ||
        printf 'Automatic rollback did not finish.\n' >&2
fi
exit 1
