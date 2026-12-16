#!/usr/bin/env bash
set -euo pipefail

environment=${1:?Set stage or prod}
case "$environment" in
  stage) branch=dev; host=10.0.3.8 ;;
  prod) branch=prod; host=10.0.3.6 ;;
  *) exit 64 ;;
esac
case "$WISHLIST_BRANCH" in
  "$branch"|"refs/heads/$branch") ;;
  *) printf 'Database delivery is enabled for %s.\n' "$branch"; exit 0 ;;
esac

read -r revision schema_hash < test-results/schema.status
[[ "$revision" =~ ^[a-z0-9_]{1,32}$ && "$schema_hash" =~ ^[a-f0-9]{64}$ ]]
repository=${DOCKER_HUB_IMAGE#docker.io/}
deployed_ref=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$DOCKER_HUB_IMAGE:$branch" |
  awk -v repo="$repository" '{ sub(/^docker[.]io\//, ""); if (index($0, repo "@sha256:") == 1) { print; exit } }')
test -n "$deployed_ref"

run_remote() {
  local key_directory="/data/teamcity_agent/conf/ssh-$1"
  ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes \
    -o UserKnownHostsFile="$key_directory/known_hosts" -i "$key_directory/id_ed25519" \
    "lazareva_241-327@$2" "$3"
}
if [[ "$environment" == prod ]]; then
  reference=$(run_remote stage 10.0.3.8 schema-status)
  printf 'STAGE reference: %s\n' "$reference"
  if [[ "$reference" != "$revision $schema_hash" ]]; then
    printf 'The approved image does not match the live STAGE schema.\n' >&2
    exit 1
  fi
fi
run_remote "$environment" "$host" "deploy-db docker.io/$deployed_ref $revision $schema_hash"
