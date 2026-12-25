# Production Ansible

Provisions and configures the production VPS serving `foi.publicinformation.ie` (`inventory.yml`, group `vps`, host `vps-publicinformation-prod`). Roles run in order (`playbook.yml`, with `force_handlers: true`): `base` (host hardening, fail2ban, UFW), `docker`, `froide` (data services in Docker, app deploy as systemd services), `bugsink` (error tracking), `search` (shared search gateway + Meilisearch, see `roles/search/README.md`), `caddy` (reverse proxy, TLS, fail2ban jail for Caddy abuse), `netdata` (system monitoring + Celery/practice queue alarms), `backup` (nightly restic to Hetzner Storage Box — see `docs/BACKUP_RESTORE.md`), `news` (the news job: isolated network, systemd timer, monthly state copy — see `roles/news/README.md`).

```bash
ansible-playbook --vault-id default@.vault_pass playbook.yml   # .vault_pass is gitignored, laptop-only
# or interactively:
ansible-playbook playbook.yml --ask-vault-pass
```

Secrets live in `group_vars/all/vault.yml` (Ansible Vault). See `docs/PRODUCTION_DEPLOY.md` for day-2 operations. Before changing the Caddy, backup or Redis config, run the matching proof harness in `infra/*-test/run_test.sh`.

## Accessing Netdata

Netdata (system metrics dashboard) is installed by the `netdata` role but bound to `127.0.0.1:19999` only — it is never exposed on the public interface (UFW also has no allow rule for the port, as a second layer). Reach it via an SSH tunnel:

```bash
ssh -L 19999:127.0.0.1:19999 root@<vps-host>
```

Then open http://127.0.0.1:19999 in a browser. No login/auth is configured — access control is entirely "you have SSH access to the box."

Health alarms (e.g. disk, memory, load thresholds) email `dave@gingertechie.com` via a local `msmtp` relay through Scaleway TEM (see `roles/netdata/templates/msmtprc.j2`) — no further setup needed to receive alerts, only to view the live dashboard.
