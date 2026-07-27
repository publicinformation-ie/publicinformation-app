# Backup & Restore Runbook

Nightly Restic backups of the production Postgres DB and media files run at
03:00 UTC via `froide-backup.timer` (see `infra/ansible/roles/backup/`).
Retention: 7 daily / 4 weekly / 3 monthly. Elasticsearch, Redis, and Caddy
state are deliberately not backed up (see the backups design decisions -
ES is a derived index, Redis is a transient Celery broker, TLS certs
re-issue via ACME).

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

# 3. Restore the DB: stream the dump straight into psql (no plaintext file, F5)
ssh root@<server-ip> "RESTIC_PASSWORD_FILE=/root/.config/froide-backup/restic.pass \
  restic -r sftp:<storagebox-user>@<storagebox-host>:froide-prod \
  -o sftp.args='-i /root/.ssh/storagebox -p 23 -o UserKnownHostsFile=/root/.ssh/storagebox_known_hosts -o StrictHostKeyChecking=yes' \
  dump <snap> froide.sql.gz | zcat | \
  docker compose -f /mnt/data/froide/compose-prod.yaml exec -T db psql -U froide -d froide"

# 4. Restore media
ssh root@<server-ip> "RESTIC_PASSWORD_FILE=/root/.config/froide-backup/restic.pass \
  restic -r sftp:<storagebox-user>@<storagebox-host>:froide-prod \
  -o sftp.args='-i /root/.ssh/storagebox -p 23 -o UserKnownHostsFile=/root/.ssh/storagebox_known_hosts -o StrictHostKeyChecking=yes' \
  restore <snap> --tag froide-prod-media --target /"

# 5. Elasticsearch is derived, never restored - rebuild it
ssh root@<server-ip> "sudo -u froide bash -c 'cd /mnt/data/froide/app && \
  DJANGO_SETTINGS_MODULE=froide.settings DJANGO_CONFIGURATION=Production \
  /usr/local/bin/uv run python manage.py search_index --rebuild -f'"

# 6. Verify: homepage request count is nonzero, search returns hits, admin login works.
```

RPO ~24h (single nightly run); RTO ~30-45 min, dominated by the Ansible run
and the Elasticsearch rebuild, not data transfer (the dataset is ~28 MB).

## Re-run the drill after

- Any change to the `db` container image or its version.
- Any change to `infra/ansible/roles/backup/templates/backup.sh.j2`.
- Any change to the pinned restic version.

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
