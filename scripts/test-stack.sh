#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="nginx-test-$(cat /proc/sys/kernel/random/uuid)"
export LOG_DIR="$PWD/tests/fixtures" SEARCH_PORT=0
export LOGSTASH_IMAGE="${LOGSTASH_IMAGE:-$COMPOSE_PROJECT_NAME:local}"
cleanup() {
  if (( $? != 0 )); then docker compose logs --tail=80 >&2; fi
  docker compose down --volumes
}
trap cleanup EXIT
docker compose config --quiet
docker compose build logstash
docker compose run --no-deps --rm logstash logstash --config.test_and_exit
docker compose up -d --no-build opensearch logstash
python3 tests/check_events.py "http://$(docker compose port opensearch 9200)"
