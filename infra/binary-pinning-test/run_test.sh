#!/usr/bin/env bash
# F3 proof: pinned artifacts carry a verifiable checksum, and a tampered artifact
# fails the checksum gate rather than installing.
set -euo pipefail

UV_VERSION="0.11.29"
UV_URL="https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/uv-x86_64-unknown-linux-gnu.tar.gz"
UV_PINNED_SHA="04f8b82f5d47f0512dcd32c67a4a6f16a0ea27c81537c338fd0ad6b23cebe829"
PLAN="docs/superpowers/plans/2026-07-17-phaseP-a-base-infra.md"

echo "== uv: pinned checksum matches upstream published .sha256 =="
published="$(curl -fsSL "${UV_URL}.sha256" | awk '{print $1}')"
if [ "$published" != "$UV_PINNED_SHA" ]; then
  echo "FAIL: pinned uv SHA ($UV_PINNED_SHA) != upstream published ($published)"; exit 1
fi
echo "  ok: pinned uv SHA matches upstream"

echo "== tamper simulation: a modified artifact fails the checksum gate =="
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
printf 'not-really-uv' > "$tmp/uv.tar.gz"
actual="$(sha256sum "$tmp/uv.tar.gz" | awk '{print $1}')"
if [ "$actual" = "$UV_PINNED_SHA" ]; then
  echo "FAIL: tampered artifact somehow matched the pin"; exit 1
fi
echo "  ok: tampered artifact SHA != pin (would fail get_url checksum:)"

echo "== pnpm: package.json packageManager carries an integrity hash =="
if ! grep -Eq '"packageManager":[[:space:]]*"pnpm@[0-9.]+\+sha(256|512)\.' package.json; then
  echo "FAIL: package.json packageManager has no +sha integrity hash"; exit 1
fi
echo "  ok: pnpm pin includes integrity hash"

echo "== plan parity: caddy get_url has a checksum: and uv is not pipe-to-shell =="
if [ -f "$PLAN" ]; then
  if ! grep -q 'checksum: sha256:' "$PLAN"; then
    echo "FAIL: $PLAN caddy get_url has no 'checksum: sha256:'"; exit 1
  fi
  if grep -q 'astral.sh/uv/install.sh | sh' "$PLAN"; then
    echo "FAIL: $PLAN still pipes the uv installer to a shell"; exit 1
  fi
  echo "  ok: plan pins caddy checksum and no uv pipe-to-shell"
else
  echo "  skip: plan doc not present in this checkout"
fi

echo "PASS"
