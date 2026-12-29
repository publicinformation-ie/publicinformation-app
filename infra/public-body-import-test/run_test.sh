#!/usr/bin/env bash
# Proof of the public-body import script and its failure mail. Renders the real
# templates of the froide role and runs them with stubs for curl, flock, python,
# journalctl and msmtp: a failed download or a held lock never reaches the
# import, the import's exit code survives, and no downloaded file is left over.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
TEMPLATES="$HERE/../ansible/roles/froide/templates"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
fail=0

check() { # check <description> <command...>
  local what="$1"
  shift
  if "$@"; then echo "ok   - $what"; else echo "FAIL - $what"; fail=1; fi
}
not() { ! "$@"; }

render() { # render <template> <dest>
  ANSIBLE_LOCALHOST_WARNING=false ansible localhost -i localhost, -c local -m template \
    -a "src=$TEMPLATES/$1 dest=$2 mode=0755" \
    -e "data_dir=$WORK/data maintainer_email=maintainer@example.invalid" \
    -e '{"public_body_import_keep_emails": ["kept-one", "kept-two"]}' \
    -e "public_body_import_max_body_drop=5 public_body_import_max_email_drop=7 public_body_import_max_email_changes=9" \
    > "$WORK/render.log" 2>&1 || { cat "$WORK/render.log"; exit 1; }
}

APP="$WORK/data/froide/app"
mkdir -p "$APP/.venv/bin" "$WORK/bin" "$WORK/tmp"
echo "DATABASE_URL=postgis://from-dotenv" > "$APP/.env"

cat > "$WORK/bin/curl" <<'STUB'
#!/bin/bash
echo "curl $*" >> "$LOG"
[ -n "${CURL_FAILS:-}" ] && exit 22
while [ $# -gt 0 ]; do [ "$1" = --output ] && echo "the csv" > "$2"; shift; done
exit 0
STUB
cat > "$WORK/bin/flock" <<'STUB'
#!/bin/bash
exit "${FLOCK_EXIT:-0}"
STUB
cat > "$APP/.venv/bin/python" <<'STUB'
#!/bin/bash
echo "python $* | $(cat "$3") | $DATABASE_URL | $PWD" >> "$LOG"
exit "${IMPORT_EXIT:-0}"
STUB
cat > "$WORK/bin/journalctl" <<'STUB'
#!/bin/bash
[ "$1" = --sync ] || echo "CommandError: Import stopped."
STUB
cat > "$WORK/bin/msmtp" <<'STUB'
#!/bin/bash
cat > "$MAIL"
STUB
chmod +x "$WORK"/bin/* "$APP/.venv/bin/python"

render import-public-bodies.sh.j2 "$WORK/import"
render public-body-import-failed.sh.j2 "$WORK/failed"
export LOG="$WORK/log" MAIL="$WORK/mail"

run() { # run <args...>; sets rc
  : > "$LOG"
  PATH="$WORK/bin:$PATH" TMPDIR="$WORK/tmp" "$WORK/import" "$@" > "$WORK/out" 2>&1
  rc=$?
}
no_leftovers() { [ -z "$(ls -A "$WORK/tmp")" ]; }

run
check "a good run exits 0" [ "$rc" -eq 0 ]
check "imports the downloaded file" grep -q "python manage.py seed_public_bodies .* | the csv |" "$LOG"
check "asks for alerts" grep -q -- "--alert" "$LOG"
check "passes the kept emails" grep -q -- "--keep-email=kept-one --keep-email=kept-two" "$LOG"
check "passes the limits" grep -q -- "--max-body-drop=5 --max-email-drop=7 --max-email-changes=9" "$LOG"
check "loads .env and runs in the app directory" grep -q "| postgis://from-dotenv | .*/froide/app$" "$LOG"
check "removes the download" no_leftovers

run --dry-run --max-body-drop=20
check "extra arguments come last, so they win" grep -q -- "--max-email-changes=9 --dry-run --max-body-drop=20 |" "$LOG"

export CURL_FAILS=1
run
unset CURL_FAILS
check "a failed download fails the run" [ "$rc" -ne 0 ]
check "a failed download never reaches the import" not grep -q python "$LOG"
check "a failed download leaves nothing behind" no_leftovers

export FLOCK_EXIT=1
run
unset FLOCK_EXIT
check "a held lock fails the run" [ "$rc" -ne 0 ]
check "a held lock never reaches the import" not grep -q python "$LOG"

export IMPORT_EXIT=1
run
unset IMPORT_EXIT
check "a failed import fails the run" [ "$rc" -eq 1 ]
check "a failed import leaves nothing behind" no_leftovers

PATH="$WORK/bin:$PATH" "$WORK/failed"
check "the failure mail goes to the maintainer" grep -qx "To: maintainer@example.invalid" "$MAIL"
check "the failure mail carries the log" grep -q "CommandError: Import stopped." "$MAIL"
check "headers end with a blank line" grep -qx "" "$MAIL"

if command -v shellcheck > /dev/null; then
  check "shellcheck" shellcheck -e SC1091 "$WORK/import" "$WORK/failed"
fi

[ "$fail" -eq 0 ] && echo "ALL PASS"
exit "$fail"
