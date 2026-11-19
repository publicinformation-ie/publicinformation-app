#!/bin/bash
set -euo pipefail

# Restic password comes from a root-only file, never an inline env assignment (F4).
export RESTIC_PASSWORD_FILE=/root/.config/froide-backup/restic.pass
REPO="sftp:__STORAGEBOX_USER__@__STORAGEBOX_HOST__:froide-prod"
SFTP_ARGS="-i /root/.ssh/storagebox -p 23 -o UserKnownHostsFile=/root/.ssh/storagebox_known_hosts -o StrictHostKeyChecking=yes"
STATUS_FILE=/var/lib/froide-backup/status

# The status file records (last-success epoch, last exit code). This trap fires
# on every exit path - including `set -e` aborting mid-pipeline when pg_dump
# dies part-way through - so a failed run is never invisible to the Netdata
# alarm. On success both fields update; on failure only the exit code updates,
# so the staleness alarm reflects how long it's actually been since data was
# safely copied off-host, not just how long since the timer last fired.
write_status() {
  local rc=$?
  local prev_epoch
  prev_epoch="$(awk '{print $1}' "$STATUS_FILE" 2>/dev/null || true)"
  prev_epoch="${prev_epoch:-0}"
  if [ "$rc" -eq 0 ]; then
    echo "$(date +%s) 0" > "$STATUS_FILE"
  else
    echo "$prev_epoch $rc" > "$STATUS_FILE"
  fi
  exit "$rc"
}
trap write_status EXIT

# F5: stream the dump straight into restic over stdin - the plaintext PII dump
# never touches disk. pg_dump runs inside the db container over the local unix
# socket, which the official postgres image trusts, so NO PGPASSWORD is needed
# (F4).
docker compose -f __DATA_DIR__/froide/compose-prod.yaml exec -T db \
  pg_dump -U froide froide | gzip | \
  restic -r "$REPO" -o sftp.args="$SFTP_ARGS" backup --stdin \
    --stdin-filename froide.sql.gz --tag froide-prod-db

# Media files are already on disk (and non-secret); back them up normally.
restic -r "$REPO" -o sftp.args="$SFTP_ARGS" backup \
  __DATA_DIR__/froide/app/files __DATA_DIR__/practice-responder \
  --tag froide-prod-media

# Bugsink (SQLite): never copy the live DB files. Take a consistent snapshot
# with the sqlite3 backup API inside the container (the image has python but
# no sqlite3 CLI), let restic pick up only the snapshot, then remove it.
docker exec bugsink python -c \
  "import sqlite3; s=sqlite3.connect('/data/db.sqlite3'); d=sqlite3.connect('/data/backup-snapshot.sqlite3'); s.backup(d); d.close(); s.close()"
restic -r "$REPO" -o sftp.args="$SFTP_ARGS" backup \
  __DATA_DIR__/bugsink/backup-snapshot.sqlite3 --tag froide-prod-bugsink
rm -f __DATA_DIR__/bugsink/backup-snapshot.sqlite3

# Prove the dump is complete and retrievable from the repository, not merely
# that pg_dump | gzip | restic all happened to exit 0. `-- PostgreSQL database
# dump complete` is a marker pg_dump emits only when it finishes cleanly.
last_lines="$(restic -r "$REPO" -o sftp.args="$SFTP_ARGS" dump latest \
  --tag froide-prod-db froide.sql.gz | zcat | tail -5)"
if ! printf '%s\n' "$last_lines" | grep -qx -- '-- PostgreSQL database dump complete'; then
  echo "backup verification failed: dump readback missing completion marker" >&2
  exit 1
fi

restic -r "$REPO" -o sftp.args="$SFTP_ARGS" forget \
  --keep-daily 7 --keep-weekly 4 --keep-monthly 3 --prune

# --read-data re-reads and re-hashes every pack file, catching silent bit-rot
# on the Storage Box; plain `check` verifies structure only.
restic -r "$REPO" -o sftp.args="$SFTP_ARGS" check --read-data

curl -sf -m 10 "__HEALTHCHECKS_URL__" > /dev/null
