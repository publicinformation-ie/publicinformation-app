#!/usr/bin/env bash
# Acceptance harness for F1 (Caddy protected-media / X-Accel-Redirect).
# Starts a mock Django upstream + a real Caddy using Caddyfile.test, then
# asserts the three F1 acceptance criteria. Exits 0 only if all pass.
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

WORK="$(mktemp -d)"
export XACCEL_MEDIA_DIR="$WORK/files"
export XACCEL_STATIC_DIR="$WORK/public"
export XACCEL_UPSTREAM=8901
mkdir -p "$XACCEL_MEDIA_DIR/foi" "$XACCEL_STATIC_DIR"
printf 'SENSITIVE-BYTES' > "$XACCEL_MEDIA_DIR/foi/secret.pdf"

python3 "$DIR/mock_upstream.py" "$XACCEL_UPSTREAM" &
UP=$!
caddy start --config "$DIR/Caddyfile.test" --adapter caddyfile >/dev/null 2>&1

cleanup() {
	caddy stop >/dev/null 2>&1
	kill "$UP" 2>/dev/null
	rm -rf "$WORK"
}
trap cleanup EXIT

# Wait for the proxy path to be live.
for _ in $(seq 1 20); do
	curl -sf http://127.0.0.1:8899/ >/dev/null 2>&1 && break
	sleep 0.25
done

fail=0
check() { # label expected actual
	if [ "$2" = "$3" ]; then
		echo "PASS: $1"
	else
		echo "FAIL: $1 (expected [$2] got [$3])"
		fail=1
	fi
}

# Test 1 (F1 access-control bypass): a direct hit on /protected must be denied,
# never the file bytes.
code=$(curl -s -o /dev/null -w '%{http_code}' \
	http://127.0.0.1:8899/protected/foi/secret.pdf)
check "direct /protected is denied" "403" "$code"

# Test 2 (F1 functional break): an authorized download must return the real
# file bytes via X-Accel-Redirect, not Django's empty redirect body.
body=$(curl -s "http://127.0.0.1:8899/download-attachment?authorized=1")
check "authorized download returns file bytes" "SENSITIVE-BYTES" "$body"

# Test 3 (permission check stays on the critical path): an unauthorized
# download must be denied by Django.
code=$(curl -s -o /dev/null -w '%{http_code}' \
	http://127.0.0.1:8899/download-attachment)
check "unauthorized download denied" "403" "$code"

exit $fail
