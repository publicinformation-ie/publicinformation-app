#!/usr/bin/env bash
# Structural parity between froide-backup.reference.sh (exercised by
# run_test.sh) and roles/backup/templates/backup.sh.j2 (what actually
# deploys). Without this check, run_test.sh could pass forever against a
# reference script that has silently diverged from the real template -
# same class of gap check_template_parity.sh in infra/caddy-xaccel-test/
# guards against for the Caddyfile.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REF="$HERE/froide-backup.reference.sh"
TEMPLATE="$HERE/../ansible/roles/backup/templates/backup.sh.j2"

normalize() {
  sed -E \
    -e 's/\{\{ *vault_storagebox_user *\}\}/__VAR__/g' \
    -e 's/__STORAGEBOX_USER__/__VAR__/g' \
    -e 's/\{\{ *vault_storagebox_host *\}\}/__VAR__/g' \
    -e 's/__STORAGEBOX_HOST__/__VAR__/g' \
    -e 's/\{\{ *data_dir *\}\}/__VAR__/g' \
    -e 's/__DATA_DIR__/__VAR__/g' \
    -e 's/\{\{ *vault_backup_healthchecks_url *\}\}/__VAR__/g' \
    -e 's/__HEALTHCHECKS_URL__/__VAR__/g' \
    "$1"
}

if [ ! -f "$TEMPLATE" ]; then
  echo "FAIL: template parity ($TEMPLATE does not exist yet)"
  exit 1
fi

if diff -u <(normalize "$REF") <(normalize "$TEMPLATE"); then
  echo "PASS: reference.sh and backup.sh.j2 are structurally identical"
  exit 0
else
  echo "FAIL: reference.sh and backup.sh.j2 have diverged (see diff above)"
  exit 1
fi
