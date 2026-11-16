# Backup & Restore Runbook

Nightly Restic backups of the production Postgres DB and media files run at
03:00 UTC via `froide-backup.timer` (see `infra/ansible/roles/backup/`).
Retention: 7 daily / 4 weekly / 3 monthly. Elasticsearch, Redis, and Caddy
state are deliberately not backed up (see the backups design decisions -
ES is a derived index, Redis is a transient Celery broker, TLS certs
re-issue via ACME).

Monitoring: on success the script pings a Healthchecks.io URL (vault
`vault_backup_healthchecks_url`, dead-man's switch), and the Netdata
`backupstatus` charts.d module raises `backup_age_stale` (warn >26h, crit >48h)
and `backup_run_failed` alarms, emailed via the netdata role's msmtp relay.

## Restore procedure

Run from a machine with SSH access to the production host and, for Step 1,
the ability to run `ansible-playbook` against it.

```bash
# 1. Rebuild the host from scratch (skip if the host is already up)
cd infra/ansible
ansible-playbook --vault-id default@.vault_pass playbook.yml

# 2. Choose a generation
ssh root@<server-ip> "RESTIC_PASSWORD_FILE=/root/.config/froide-backup/restic.pass \
  restic -r sftp:<storagebox-user>@<storagebox-host>:froide-prod \
  -o sftp.args='-i /root/.ssh/storagebox -p 23 -o UserKnownHostsFile=/root/.ssh/storagebox_known_hosts -o StrictHostKeyChecking=yes' \
  snapshots"

# 3a. Stop the app services so nothing holds a connection, then recreate the database empty
#     (migrate already ran the schema in step 1 - the dump carries its own schema, so this
#     must be empty before the restore, not pre-migrated). The app runs as host systemd
#     units, not containers; only db/redis/elasticsearch/practice-responder are in compose.
ssh root@<server-ip> "systemctl stop froide-gunicorn froide-celery-worker froide-celery-beat"
ssh root@<server-ip> "docker compose -f /mnt/data/froide/compose-prod.yaml exec -T db \
  psql -U froide -d postgres -c 'DROP DATABASE froide;' -c 'CREATE DATABASE froide OWNER froide;'"

# 3b. Restore the DB: stream the dump straight into psql (no plaintext file, F5), fail loudly on any error
ssh root@<server-ip> "RESTIC_PASSWORD_FILE=/root/.config/froide-backup/restic.pass \
  restic -r sftp:<storagebox-user>@<storagebox-host>:froide-prod \
  -o sftp.args='-i /root/.ssh/storagebox -p 23 -o UserKnownHostsFile=/root/.ssh/storagebox_known_hosts -o StrictHostKeyChecking=yes' \
  dump <snap> froide.sql.gz | zcat | \
  docker compose -f /mnt/data/froide/compose-prod.yaml exec -T db psql -U froide -d froide -v ON_ERROR_STOP=1"

# 4. Restore media
ssh root@<server-ip> "RESTIC_PASSWORD_FILE=/root/.config/froide-backup/restic.pass \
  restic -r sftp:<storagebox-user>@<storagebox-host>:froide-prod \
  -o sftp.args='-i /root/.ssh/storagebox -p 23 -o UserKnownHostsFile=/root/.ssh/storagebox_known_hosts -o StrictHostKeyChecking=yes' \
  restore latest --tag froide-prod-media --target /"

# 5. Elasticsearch is derived, never restored - rebuild it. Load .env first: it carries
#    DJANGO_CONFIGURATION=Production and the DB/Redis/ES credentials the shell lacks.
ssh root@<server-ip> "sudo -u froide bash -c 'cd /mnt/data/froide/app && \
  set -a && . ./.env && set +a && \
  /usr/local/bin/uv run python manage.py search_index --rebuild -f'"

# 6. Restart the app services stopped in step 3a, then verify: homepage request
#    count is nonzero, search returns hits, admin login works.
ssh root@<server-ip> "systemctl start froide-gunicorn froide-celery-worker froide-celery-beat"
```

RPO ~24h (single nightly run); RTO ~30-45 min, dominated by the Ansible run
and the Elasticsearch rebuild, not data transfer (the dataset is ~28 MB).

## Re-run the drill after

- Any change to the `db` container image or its version.
- Any change to `infra/ansible/roles/backup/templates/backup.sh.j2`.
- Any change to the pinned restic version.

Before deploying any change to `backup.sh.j2`, also run
`bash infra/backup-script-test/run_test.sh` - it includes a reference↔template
parity check that catches drift between the template and its test double,
plus the happy-path/failure-mode tests, without needing production access.

## Drill record

| Date | Snapshot | `foirequest_foirequest` rows (live / restored) | `publicbody_publicbody` rows (live / restored) | Result |
|---|---|---|---|---|
| 2026-07-27 | `3685a483` | 8 / 8 | 232 / 232 | PASS |

## Residual risks (accepted, not covered by this runbook)

1. `.vault_pass` is laptop-only and gitignored — every restore path above
   depends on it to decrypt `vault_restic_password`. Laptop loss means
   unreadable backups.
2. `infra/terraform/prod/terraform.tfstate` is laptop-only — rebuilding DNS
   and TEM from scratch would require `terraform import`.
3. Vendor concentration: the VPS and the Storage Box are both Hetzner.
4. A compromised VPS holds write credentials to the restic repository;
   Storage Box snapshots mitigate but don't eliminate this.
