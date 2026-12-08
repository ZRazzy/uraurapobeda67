#!/usr/bin/env bash
set -euo pipefail

app_image=${1:?Usage: bash ci/run-tests.sh APP_IMAGE [REPORT_DIR]}
report_dir=${2:-test-results}
mkdir -p -- "$report_dir"
rm -f -- "$report_dir/junit.xml"

context=$(mktemp -d)
suffix=${context##*.}
run_id="wishlist-test-${suffix,,}"
database="$run_id-db"
runner="$run_id-run"
test_image="$run_id:local"

cleanup() {
  docker rm -f "$runner" "$database" >/dev/null 2>&1 || true
  docker network rm "$run_id" >/dev/null 2>&1 || true
  docker image rm "$test_image" >/dev/null 2>&1 || true
  rm -rf -- "$context"
}
trap cleanup EXIT

cp -- ci/Dockerfile.tests "$context/Dockerfile"
cp -- requirements-test.txt "$context/"
cp -a -- tests "$context/"
docker build --build-arg "APP_IMAGE=$app_image" --tag "$test_image" "$context"

docker network create --internal "$run_id" >/dev/null
docker run -d --name "$database" --network "$run_id" --network-alias db \
  --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_DB=wishlist_test -e POSTGRES_USER=wishlist_test \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:17-alpine >/dev/null

if ! timeout 45s bash -c '
  until docker exec "$1" pg_isready -h 127.0.0.1 -U wishlist_test -d wishlist_test >/dev/null 2>&1; do
    sleep 1
  done
' _ "$database"; then
  docker logs "$database" >&2
  exit 1
fi

docker create --name "$runner" --network "$run_id" \
  -e DATABASE_URL=postgresql+psycopg://wishlist_test@db:5432/wishlist_test \
  "$test_image" >/dev/null

status=0
timeout 150s docker start -a "$runner" || status=$?
if [[ "$status" -eq 0 ]]; then
  status=$(docker inspect --format '{{.State.ExitCode}}' "$runner")
fi
if ! docker cp "$runner:/reports/junit.xml" "$report_dir/junit.xml"; then
  printf 'The test run did not produce a JUnit report.\n' >&2
  if [[ "$status" -eq 0 ]]; then
    status=1
  fi
fi
if [[ "$status" -eq 0 ]]; then
  bash ci/db-schema.sh dump "$database" > "$report_dir/schema.sql"
  bash ci/db-schema.sh status "$database" > "$report_dir/schema.status"
  if [[ -n ${WISHLIST_BUILD_ID:-} || -f db/schema.sql ]]; then
    diff -u db/schema.sql "$report_dir/schema.sql"
  fi
fi
exit "$status"
