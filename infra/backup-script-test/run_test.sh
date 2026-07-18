#!/usr/bin/env bash
# F4/F5 proof: the backup script writes NO plaintext dump to disk, passes NO secret
# on any command line (PGPASSWORD / RESTIC_PASSWORD=), and streams via restic --stdin.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
REF="$HERE/froide-backup.reference.sh"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
argv_log="$work/argv.log"

# Stub external commands. Each stub logs its own argv so we can assert no secret leaks.
mkdir -p "$work/bin"
cat > "$work/bin/docker" <<STUB
#!/bin/bash
echo "docker \$*" >> "$argv_log"
# emulate: pg_dump -> stdout (this is the only thing that reads from the DB)
printf 'PLAINTEXT-DUMP-BYTES'
STUB
cat > "$work/bin/restic" <<STUB
#!/bin/bash
echo "restic \$*" >> "$argv_log"
cat > /dev/null   # consume stdin so the pipe closes cleanly
STUB
cat > "$work/bin/gzip" <<STUB
#!/bin/bash
cat   # pass-through
STUB
cat > "$work/bin/curl" <<STUB
#!/bin/bash
echo "curl \$*" >> "$argv_log"
STUB
chmod +x "$work/bin/"*

# Render the reference: fill placeholders, redirect DUMP-related paths into $work.
rendered="$work/froide-backup.sh"
sed -e "s#__STORAGEBOX_USER__#u#g" \
    -e "s#__STORAGEBOX_HOST__#h#g" \
    -e "s#__DATA_DIR__#$work/data#g" \
    -e "s#__HEALTHCHECKS_URL__#http://example.invalid/hc#g" \
    "$REF" > "$rendered"
chmod +x "$rendered"
mkdir -p "$work/data/froide/app/files"

# RESTIC_PASSWORD_FILE points at a root-only path; create a stand-in for the test.
mkdir -p "$work/pass"; echo "test-restic-pass" > "$work/pass/restic.pass"
sed -i.bak "s#/root/.config/froide-backup/restic.pass#$work/pass/restic.pass#" "$rendered"

echo "== run the backup script with stubbed externals =="
PATH="$work/bin:$PATH" bash "$rendered"

echo "== assert: no plaintext .sql.gz left anywhere under the data dir =="
if find "$work/data" -name '*.sql.gz' | grep -q .; then
  echo "FAIL: a plaintext .sql.gz was written to disk"; exit 1
fi
echo "  ok: no plaintext dump on disk"

echo "== assert: restic invoked with --stdin =="
if ! grep -q -- '--stdin' "$argv_log"; then
  echo "FAIL: restic was not called with --stdin (dump not streamed)"; exit 1
fi
echo "  ok: dump streamed via restic --stdin"

echo "== assert: no secret passed on any command line =="
if grep -Eq 'PGPASSWORD=|RESTIC_PASSWORD=' "$argv_log" "$rendered"; then
  echo "FAIL: a secret is assigned inline on a command line"; exit 1
fi
echo "  ok: no PGPASSWORD= / RESTIC_PASSWORD= inline assignment"

echo "PASS"
