# Cost and uptime alerts

## Uptime (Healthchecks.io, EU)

`froide-uptime-check.timer` (netdata role, root) runs every 5 minutes. It curls `https://foi.publicinformation.ie/` through Bunny (15s timeout, must be a non-error response, `curl -f`) and pings the Healthchecks URL, or `<url>/fail` on failure. Healthchecks also alerts on missed pings, so a dead host or dead timer alerts too. This is external to the host's own monitoring (Netdata), so it covers whole-host and CDN failures.

Setup: create a check on healthchecks.io (period 5 min, grace 5 min, email to the maintainer), then put its ping URL in the vault as `vault_uptime_healthchecks_url` (`ansible-vault edit`; never echo it). The unit is skipped entirely while the variable is undefined. The URL lives only in the root-only 0700 script, as with `backup.sh`.

## Bugsink (error tracking)

- URL: https://bugsink.publicinformation.ie (Bunny-accelerated A record in `infra/terraform/prod/dns.tf`; Caddy site block sets `Cache-Control: no-store`).
- Runs as container `bugsink` (image pinned in `bugsink_image`, vars.yml; currently `bugsink/bugsink:2.6.3`), bound to `127.0.0.1:8200`, SQLite in `/mnt/data/bugsink` (uid 14237). Registration closed (`USER_REGISTRATION=CB_NOBODY`, `SINGLE_USER=True`); phone-home off. Secrets are in `/etc/bugsink.env` (0600).
- Login: email = `maintainer_email`, password = `vault_bugsink_admin_password`.
- Create the DSN: log in, create a project (Django), copy its DSN, then `ansible-vault edit` to set `vault_bugsink_dsn` (do not print it) and re-run the playbook with the froide role. The app skips reporting while the DSN is empty. The app scrubs request bodies, cookies, query strings, auth/IP headers, user details (id only) and local variables before sending (`froide/error_reporting.py`).
- Backup: `backup.sh` takes a consistent snapshot with Python's sqlite3 backup API inside the container, backs up only the snapshot (restic tag `froide-prod-bugsink`) and deletes it. Never copy the live DB.
- Upgrade: check Bugsink release notes, bump `bugsink_image`, run the playbook (compose recreates the container; migrations run on start). Keep the exact-version pin.
- CSP reports: wired 2026-11-19. `env.j2` derives `DJANGO_CSP_REPORT_URI` from the DSN as `https://bugsink.publicinformation.ie/api/<project>/security/?sentry_key=<public key>` (content type `application/csp-report`); reports show up as `CSP: …` issues. The key is Bugsink's public ingest key, so anyone could post to the project; Bugsink's quotas bound that.
- Done on prod 2026-11-19: team `publicinformation`, project `froide-prod` (pk 1), created with `bugsink-manage shell`; the DSN went to a root-only file, was fetched with `ansible -m fetch` and appended to the vault, then all copies deleted. Bugsink trusts `X-Real-Ip` only (it refuses `USE_X_REAL_IP` together with `USE_X_FORWARDED_FOR`). Login: `maintainer_email` + `vault_bugsink_admin_password` (`ansible-vault view`).

## Outbound traffic alarm

Netdata `egress_sustained` (`/etc/netdata/health.d/egress.conf`): 1h average outbound above 15 Mbit/s warns, above 30 Mbit/s is critical. Hetzner includes 20 TB/month, about 60 Mbit/s sustained, and has no traffic alerts of its own. It applies to every interface on the `net.net` chart (including docker bridges); tune after observing real traffic.

## Manual console steps (cannot be automated here)

- Scaleway: Billing > Cost management / consumption alerts, set a monthly budget threshold with email to the maintainer (verify in console).
- Bunny: Account > Billing, enable usage and balance alerts and set a low-balance email threshold; check pull zone bandwidth alerts (verify in console).
- Hetzner: no traffic alerts available; the Netdata alarm above covers it. Check Cloud console > Billing for budget alerts (verify in console).
