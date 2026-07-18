#!/bin/bash
set -euo pipefail

# Restic password comes from a root-only file, never an inline env assignment.
export RESTIC_PASSWORD_FILE=/root/.config/froide-backup/restic.pass
REPO="sftp:__STORAGEBOX_USER__@__STORAGEBOX_HOST__:froide-prod"
SFTP_ARGS="-i /root/.ssh/storagebox -p 23 -o UserKnownHostsFile=/root/.ssh/storagebox_known_hosts -o StrictHostKeyChecking=yes"

# F5: stream the dump straight into restic over stdin — the plaintext PII dump never
# touches disk. pg_dump runs inside the db container over the local unix socket, which
# the official postgres image trusts, so NO PGPASSWORD is needed (F4).
docker compose -f __DATA_DIR__/froide/compose-prod.yaml exec -T db \
  pg_dump -U froide froide | gzip | \
  restic -r "$REPO" -o sftp.args="$SFTP_ARGS" backup --stdin \
    --stdin-filename froide.sql.gz --tag froide-prod-db

# Media files are already on disk (and non-secret); back them up normally.
restic -r "$REPO" -o sftp.args="$SFTP_ARGS" backup __DATA_DIR__/froide/app/files \
  --tag froide-prod-media

restic -r "$REPO" -o sftp.args="$SFTP_ARGS" forget \
  --keep-daily 7 --keep-weekly 4 --keep-monthly 3 --prune

curl -sf -m 10 "__HEALTHCHECKS_URL__" > /dev/null
