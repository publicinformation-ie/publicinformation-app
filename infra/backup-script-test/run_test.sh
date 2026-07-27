#!/usr/bin/env bash
# F4/F5 proof + failure-mode proof: the backup script writes NO plaintext dump
# to disk, passes NO secret on any command line (PGPASSWORD= / RESTIC_PASSWORD=),
# streams via restic --stdin, and - critically - actually fails (nonzero exit)
# when pg_dump dies mid-pipe or when the read-back completion marker is
# missing. Without `pipefail` a dying pg_dump is invisible; without the
# read-back assertion a truncated-but-nonzero dump still produces a
# "successful" snapshot and every monitor reports success.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
REF="$HERE/froide-backup.reference.sh"
overall_fail=0

# render_script <work_dir>: writes $work_dir/froide-backup.sh (placeholders
# filled, secrets/paths redirected into $work_dir), chmod +x.
render_script() {
  local work="$1"
  local rendered="$work/froide-backup.sh"
  sed -e "s#__STORAGEBOX_USER__#u#g" \
      -e "s#__STORAGEBOX_HOST__#h#g" \
      -e "s#__DATA_DIR__#$work/data#g" \
      -e "s#__HEALTHCHECKS_URL__#http://example.invalid/hc#g" \
      "$REF" > "$rendered"
  sed -i.bak "s#/root/.config/froide-backup/restic.pass#$work/pass/restic.pass#" "$rendered"
  sed -i.bak "s#/var/lib/froide-backup/status#$work/status#" "$rendered"
  chmod +x "$rendered"
  mkdir -p "$work/data/froide/app/files" "$work/data/practice-responder"
  mkdir -p "$work/pass"; echo "test-restic-pass" > "$work/pass/restic.pass"
}

# make_restic_stub <work_dir>: shared restic stub for all three tests. Only
# consumes stdin when actually piped to (--stdin call) - a bare `cat > /dev/null`
# on every invocation would hang forever on calls that aren't part of a pipe
# (restic backup <paths>, forget, check --read-data), since their stdin
# inherits from the harness's own stdin rather than closing at EOF.
make_restic_stub() {
  local work="$1"
  cat > "$work/bin/restic" <<'STUB'
#!/bin/bash
echo "restic $*" >> "$ARGV_LOG"
case " $* " in
  *" --stdin "*)
    cat > /dev/null
    ;;
  *" dump "*)
    cat "$DUMP_REPLAY_FILE"
    ;;
esac
STUB
  chmod +x "$work/bin/restic"
}

stub_curl() {
  local work="$1"
  cat > "$work/bin/curl" <<'STUB'
#!/bin/bash
echo "curl $*" >> "$ARGV_LOG"
STUB
  chmod +x "$work/bin/curl"
}

echo "=== check: template parity ==="
if "$HERE/check_template_parity.sh"; then
  echo "  ok"
else
  overall_fail=1
fi

echo
echo "=== test: happy path (F4/F5 + read-back succeeds) ==="
work="$(mktemp -d)"; mkdir -p "$work/bin"
export ARGV_LOG="$work/argv.log"
export DUMP_REPLAY_FILE="$work/dump-replay.gz"
printf 'PLAINTEXT-DUMP-BYTES\n--\n-- PostgreSQL database dump complete\n--\n' | gzip > "$DUMP_REPLAY_FILE"
cat > "$work/bin/docker" <<'STUB'
#!/bin/bash
echo "docker $*" >> "$ARGV_LOG"
printf 'PLAINTEXT-DUMP-BYTES\n--\n-- PostgreSQL database dump complete\n--\n'
STUB
chmod +x "$work/bin/docker"
make_restic_stub "$work"
stub_curl "$work"
render_script "$work"

if PATH="$work/bin:$PATH" bash "$work/froide-backup.sh"; then
  echo "  ok: script exited 0"
else
  echo "FAIL: happy-path script should have exited 0"; overall_fail=1
fi
if find "$work/data" -name '*.sql.gz' | grep -q .; then
  echo "FAIL: a plaintext .sql.gz was written to disk"; overall_fail=1
else
  echo "  ok: no plaintext dump on disk"
fi
if ! grep -q -- '--stdin' "$ARGV_LOG"; then
  echo "FAIL: restic was not called with --stdin"; overall_fail=1
else
  echo "  ok: dump streamed via restic --stdin"
fi
if grep -Eq 'PGPASSWORD=|RESTIC_PASSWORD=' "$ARGV_LOG" "$work/froide-backup.sh"; then
  echo "FAIL: a secret is assigned inline on a command line"; overall_fail=1
else
  echo "  ok: no PGPASSWORD= / RESTIC_PASSWORD= inline assignment"
fi
if grep -qE '^[0-9]+ 0$' "$work/status" 2>/dev/null; then
  echo "  ok: status file records success"
else
  echo "FAIL: status file missing or does not record success"; overall_fail=1
fi
rm -rf "$work"

echo
echo "=== test: truncated dump is rejected (pg_dump dies mid-pipe) ==="
work="$(mktemp -d)"; mkdir -p "$work/bin"
export ARGV_LOG="$work/argv.log"
export DUMP_REPLAY_FILE="$work/dump-replay.gz"
printf 'unused' | gzip > "$DUMP_REPLAY_FILE"
cat > "$work/bin/docker" <<'STUB'
#!/bin/bash
echo "docker $*" >> "$ARGV_LOG"
printf 'PARTIAL-BYTES-ONLY'
exit 1
STUB
chmod +x "$work/bin/docker"
make_restic_stub "$work"
stub_curl "$work"
render_script "$work"

if PATH="$work/bin:$PATH" bash "$work/froide-backup.sh"; then
  echo "FAIL: script exited 0 despite pg_dump dying mid-pipe (pipefail missing?)"; overall_fail=1
else
  echo "  ok: script exited nonzero"
fi
if grep -qE '^[0-9]+ [1-9][0-9]*$' "$work/status" 2>/dev/null; then
  echo "  ok: status file records the nonzero exit code"
else
  echo "FAIL: status file did not record the failure"; overall_fail=1
fi
rm -rf "$work"

echo
echo "=== test: missing completion marker is rejected ==="
work="$(mktemp -d)"; mkdir -p "$work/bin"
export ARGV_LOG="$work/argv.log"
export DUMP_REPLAY_FILE="$work/dump-replay.gz"
printf 'SOME-OTHER-FINAL-LINE\n' | gzip > "$DUMP_REPLAY_FILE"
cat > "$work/bin/docker" <<'STUB'
#!/bin/bash
echo "docker $*" >> "$ARGV_LOG"
printf 'PLAINTEXT-DUMP-BYTES\n-- PostgreSQL database dump complete\n'
STUB
chmod +x "$work/bin/docker"
make_restic_stub "$work"
stub_curl "$work"
render_script "$work"

if PATH="$work/bin:$PATH" bash "$work/froide-backup.sh"; then
  echo "FAIL: script exited 0 despite a missing completion marker"; overall_fail=1
else
  echo "  ok: script exited nonzero"
fi
rm -rf "$work"

echo
if [ "$overall_fail" -eq 0 ]; then
  echo "PASS"
else
  echo "OVERALL: FAIL"
fi
exit "$overall_fail"
