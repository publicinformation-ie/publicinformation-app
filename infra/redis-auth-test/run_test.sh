#!/usr/bin/env bash
# F6 proof: a requirepass-protected Redis rejects unauthenticated commands (NOAUTH)
# and accepts authenticated ones. Self-contained (spins a throwaway container).
# Also parity-checks the gitignored compose template when it is present locally.
set -euo pipefail

IMAGE="redis:7-alpine"
TESTPASS="f6-test-$$"
NAME="f6-redis-test-$$"
PLAN="docs/superpowers/plans/2026-07-17-phaseP-a-base-infra.md"

cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT

echo "== runtime proof: requirepass rejects unauth, accepts auth =="
docker run -d --name "$NAME" -p 127.0.0.1:6399:6379 "$IMAGE" \
  redis-server --requirepass "$TESTPASS" >/dev/null

# Wait for the server to accept connections.
for _ in $(seq 1 30); do
  docker exec "$NAME" redis-cli -a "$TESTPASS" ping >/dev/null 2>&1 && break
  sleep 0.5
done

unauth="$(docker exec "$NAME" redis-cli ping 2>&1 || true)"
if ! grep -qi 'NOAUTH' <<<"$unauth"; then
  echo "FAIL: unauthenticated ping was not rejected (got: $unauth)"; exit 1
fi
echo "  ok: unauthenticated ping -> NOAUTH"

auth="$(docker exec "$NAME" redis-cli -a "$TESTPASS" ping 2>/dev/null || true)"
if [ "$auth" != "PONG" ]; then
  echo "FAIL: authenticated ping did not return PONG (got: $auth)"; exit 1
fi
echo "  ok: authenticated ping -> PONG"

echo "== template parity: compose Redis command carries --requirepass =="
if [ -f "$PLAN" ]; then
  if ! grep -q -- '--requirepass' "$PLAN"; then
    echo "FAIL: $PLAN Redis command has no --requirepass"; exit 1
  fi
  echo "  ok: plan template pins --requirepass"
else
  echo "  skip: plan doc not present in this checkout"
fi

echo "PASS"
