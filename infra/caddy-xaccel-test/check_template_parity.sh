#!/usr/bin/env bash
# Guards that the shipped Caddyfile.j2 keeps the F1-safe protected-media
# handling and never reintroduces the vulnerable public /protected block.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TEMPLATE="$ROOT/docs/superpowers/plans/2026-07-17-phaseP-a-base-infra.md"

fail=0
must_have() { # label pattern
	if grep -qF "$2" "$TEMPLATE"; then
		echo "PASS: $1"
	else
		echo "FAIL: $1 (missing: $2)"
		fail=1
	fi
}
must_not_have() { # label pattern
	if grep -qF "$2" "$TEMPLATE"; then
		echo "FAIL: $1 (found forbidden: $2)"
		fail=1
	else
		echo "PASS: $1"
	fi
}

must_not_have "no public handle_path for /protected" "handle_path /protected/*"
must_have "direct /protected is denied" "handle /protected/* {"
must_have "denied with 403" "error 403"
must_have "X-Accel matcher present" "@accel header X-Accel-Redirect *"
must_have "X-Accel response is intercepted" "handle_response @accel {"
must_have "prefix stripped before serving" "uri strip_prefix /protected"

exit $fail
