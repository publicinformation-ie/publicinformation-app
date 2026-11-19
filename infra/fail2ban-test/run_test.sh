#!/usr/bin/env bash
# H9 proof: caddy-abuse fail2ban filter, never-ban check and Bunny block action.
# Builds a throwaway ubuntu:24.04 container (fail2ban 1.0.2), mounts the role
# files read-only (so the files under test ARE the ones Ansible deploys) and
# runs inner.sh. Fake API keys only; the mock Bunny API runs inside the container.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
INFRA="$(cd "$HERE/.." && pwd)"
NAME="h9-fail2ban-test-$$"
cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT

docker run -d --name "$NAME" ubuntu:24.04 sleep 600 >/dev/null
docker exec "$NAME" bash -c 'apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq fail2ban python3 >/dev/null 2>&1'
docker cp "$INFRA/ansible" "$NAME:/ansible"
docker cp "$HERE" "$NAME:/h9"
docker exec "$NAME" bash /h9/inner.sh
echo "ALL H9 CHECKS PASSED"
