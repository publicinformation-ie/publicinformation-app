# Production Deploy & Operations

The app is served at `https://foi.publicinformation.ie` (behind Bunny CDN;
apex/`www` point at the separate Astro site's pullzone).

Infra-as-code lives in `infra/terraform/prod/` (Hetzner VPS + data volume,
apex/`www`/`foi` DNS), `infra/terraform/dev-wiring/` (the actual FOI email/DNS
wiring — DNS + Scaleway TEM resources, despite the "dev-wiring" name), and
`infra/ansible/` (host provisioning and app deploy; roles `base`, `docker`,
`froide`, `caddy`, `netdata`, `backup` — see `infra/ansible/README.md`).
Terraform state is local-only (gitignored). Secrets/config for the running app are
templated from `infra/ansible/roles/froide/templates/env.j2` combined with
`infra/ansible/group_vars/all/vault.yml` (Ansible Vault-encrypted) and, for the
Celery Redis URLs, the `.env` task in `infra/ansible/roles/froide/tasks/main.yml`.

## What runs where

- **Host systemd units** (env from `/mnt/data/froide/app/.env` via
  `EnvironmentFile=`): `froide-gunicorn`, `froide-celery-worker` (consumes
  every queue in `CELERY_TASK_ROUTES` via `-Q`), `froide-celery-beat`, `caddy`,
  `netdata`, `froide-backup.timer`, `froide-public-body-import.timer` (see
  "Public-body import"), `bunny-trusted-proxies-refresh.timer`.
- **Docker compose** (`/mnt/data/froide/compose-prod.yaml`): `db`
  (Postgres/PostGIS), `redis`, `practice-responder` — every port bound to
  `127.0.0.1` only (Docker's iptables rules bypass UFW, so never `0.0.0.0`).
- **No Elasticsearch.** It was retired to free memory on the VPS.
  `Production` sets `FROIDE_SEARCH_ENABLED = False` and turns Elasticsearch
  syncing off. Listing, filtering, facets and feeds come from Postgres; public
  body search matches names and alternative names through Postgres `unaccent`
  (migration `publicbody.0056`); request text search uses the shared search
  gateway (`publicinformation-search`, `app-requests` scope). Document page
  search and OpenRefine reconciliation remain off. If the gateway is empty in
  the env or unreachable, browsing still works and text search shows the
  unavailable notice (503 with `Retry-After` for the search API and feeds).
  Dev, test and CI still use Elasticsearch. The old index directory
  `/mnt/data/elasticsearch` is no longer used and can be deleted.
- **Redis requires a password** (`--requirepass`, vault `vault_redis_password`);
  the Celery broker/result URLs in `.env` carry it, as does the Netdata
  queue-depth module config. Any ad-hoc `manage.py` or ansible task that queues
  a Celery task must load `.env` (see below). Proof harness:
  `infra/redis-auth-test/run_test.sh`.
- **Caddy** terminates TLS (Bunny DNS-01), serves `:80` without redirect as
  Bunny's origin-pull channel, trusts `X-Real-Ip` only from Bunny edge IPs
  (list refreshed by timer), **overwrites** `X-Forwarded-For` to gunicorn with
  the resolved visitor IP, refuses direct `/protected/*` requests and serves
  protected media only via Django's X-Accel redirect
  (`infra/caddy-xaccel-test/run_test.sh`). Access log: JSON file at
  `/mnt/data/caddy/access.log` (rolled at 100 MB, 14 kept) feeding the
  `caddy-abuse` fail2ban jail.
- **Netdata** on `127.0.0.1:19999` only (SSH tunnel), alarms emailed via msmtp
  through TEM: Celery queue depth, practice queue overdue, backup age/failure.

See `docs/superpowers/plans/2026-07-17-phaseP-{a,b,c}-*.md` and
`docs/superpowers/plans/2026-07-20-phaseP-c-remaining-handoff.md` for the
full build history (local working notes, gitignored, not tracked in git).

## Day-2 operations

```bash
# Redeploy after a code or config change
cd infra/ansible
ansible-playbook --vault-id default@.vault_pass playbook.yml

# App service status
ssh root@<server-ip> "systemctl status caddy froide-gunicorn froide-celery-worker froide-celery-beat"

# Tail logs for a service — app/service logs go to journald only; the one
# file-based log is Caddy's JSON access log at /mnt/data/caddy/access.log
ssh root@<server-ip> "journalctl -u froide-celery-worker -f"
ssh root@<server-ip> "journalctl -u froide-gunicorn -f"
ssh root@<server-ip> "journalctl -u caddy -f"
ssh root@<server-ip> "docker compose -f /mnt/data/froide/compose-prod.yaml logs practice-responder --tail 200"

# Import the public bodies by hand: see "Public-body import" below.

# One-off manage.py command on prod. Load .env first: the services get their
# settings (DB, Redis password for Celery, etc.) from it via systemd, and a
# shell does not. Without it, anything that queues a Celery task fails with a
# Redis AuthenticationError. The same applies to any ansible task running
# manage.py, which must pass the needed DJANGO_* vars matching env.j2.
cd infra/ansible
ansible all -b --become-user froide --vault-id default@.vault_pass -m shell -a \
  "cd /mnt/data/froide/app && set -a && . ./.env && set +a && \
   /usr/local/bin/uv run python manage.py <command>"
```

Nightly backups (Postgres + media, Restic to Hetzner Storage Box) and a
verified restore drill are deployed — see `docs/BACKUP_RESTORE.md` for the
restore procedure and drill record.

## Public-body import

`/usr/local/bin/froide-import-public-bodies` downloads the published CSV
(data.publicinformation.ie) to a temporary file, checks it and imports it.
`froide-public-body-import.timer` runs it daily at 06:30 Irish time; the Ansible
tag `seed-public-bodies` runs the same script by hand. What it reads, and when
it refuses to run: IF-09 in `docs/INTEGRATION.md`.

The CSV wins over the Froide admin: an address corrected in the admin is
overwritten by the next run. Correct it in the publicinformation-data repo.
Importing sends nothing to public bodies.

```bash
cd infra/ansible
# Report what would change; writes nothing to the database
ansible-playbook --vault-id default@.vault_pass playbook.yml \
  --tags seed-public-bodies -e seed_dry_run=true
# Import
ansible-playbook --vault-id default@.vault_pass playbook.yml --tags seed-public-bodies
# Import past a limit, once, after checking the dry run
ansible-playbook --vault-id default@.vault_pass playbook.yml \
  --tags seed-public-bodies -e 'seed_args="--max-body-drop=10"'
```

The tag does not update the application code. Run the full playbook first if
the import command changed.

**Settings** (defaults in `roles/froide/defaults/main.yml`, set in
`group_vars/all/vars.yml`; run the full playbook to apply them):

| Variable | Meaning |
|---|---|
| `public_body_import_timer_enabled` | Turns the daily run on. Off by default |
| `public_body_import_time` | Time of the daily run, Europe/Dublin |
| `public_body_import_max_body_drop`, `public_body_import_max_email_drop` | Limits, in percent of what the app has now |
| `public_body_import_keep_emails` | Slugs whose email the import leaves alone. Each is listed in the report if it differs from the CSV |

**Turning the timer on** (not done yet):

1. Merge, then run the full playbook with the timer still off.
2. Run the dry run above, and have the maintainer approve the output.
3. Decide on the slugs in `public_body_import_keep_emails` and remove those the
   CSV may overwrite.
4. Set `public_body_import_timer_enabled: true` and run the full playbook. The
   first run is at the next 06:30, not at once.

**Emails to the maintainer:**

- *"Public body emails: N changed, N cleared"*: these addresses decide where FOI
  requests are sent, so check each one. The mail goes out before the import is
  saved; if it cannot be sent, nothing is saved.
- *"Public-body import FAILED"*: the mail has the log. The usual cause is one
  of the checks. If the CSV is wrong, fix the data repo; the next run picks it
  up. If a large drop is right, import once with a higher limit.

```bash
ssh root@<server-ip> "systemctl list-timers froide-public-body-import.timer"
ssh root@<server-ip> "journalctl -u froide-public-body-import -n 100"
```

Bodies that leave the CSV stay in the app and count towards the body limit on
every run, so deal with the ones the report lists. It also lists bodies made by
hand. Nothing is deleted or merged automatically. To merge two bodies, use
"Replace public bodies with..." in the admin, then delete the empty one.

The script and the failure mail are tested by
`infra/public-body-import-test/run_test.sh`.

## App request search (shared search gateway)

The FOI app publishes public, listable requests to the `app-requests` scope
and searches that scope for text queries. Browsing (`/requests/`, directory,
filters, feeds) never depends on the gateway. Each production deploy below
needs the maintainer's go-ahead.

**Before you start:**

- Production checks out `main` from GitHub, so merge the change first. Run the
  playbooks from a clean, up-to-date `main` checkout.
- Both app keys must be in the vault before ANY full playbook run. The `froide`
  role runs before the `search` role, so a missing key updates the app and then
  fails the play part-way. Generate each with `openssl rand -hex 32` (hex is
  also safe when a shell sources `.env`), and add them as
  `vault_search_app_read_key` and `vault_search_app_ingest_key` (plaintext,
  different from each other):
  ```bash
  cd infra/ansible
  ansible-vault edit --vault-id default@.vault_pass group_vars/all/vault.yml
  ```

**Rollout (staged):**

1. Deploy the scope and keys (`scopes.yaml.j2` hashes the plaintext):
   ```bash
   cd infra/ansible
   ansible-playbook --vault-id default@.vault_pass playbook.yml --tags search,caddy
   ```
   Check `curl -s https://search-api.publicinformation.ie/v1/health` lists
   `app-requests` alongside the seven `web-*` scopes, and that a website
   search still returns results. Check that each app key is refused (403) on a
   `web-*` scope: `app-read` on `GET /v1/search?scope=web-foi&q=test`, and
   `app-ingest` on `GET /v1/scopes/web-foi/rebuild`, each sent as
   `Authorization: Bearer <key>`. `web-read` has no access to `app-requests`.
2. Deploy the app with the gateway settings still empty: in
   `infra/ansible/group_vars/all/vars.yml` keep `search_gateway_url`,
   `search_gateway_read_key` and `search_gateway_ingest_key` as `""`. The
   `publicbody.0056` migration enables Postgres `unaccent`. Verify the request
   list, directory, filters and feeds show content in production and text
   search still shows the unavailable notice.
3. Review the text, then index it.
   - Print exactly the records a sync would send, as JSON. The dry run needs no
     gateway settings, sends nothing and writes nothing:
     ```bash
     cd infra/ansible
     ansible all -b --become-user froide --vault-id default@.vault_pass -m shell -a \
       "cd /mnt/data/froide/app && set -a && . ./.env && set +a && \
        /usr/local/bin/uv run python manage.py sync_search_gateway --dry-run"
     ```
   - A person reads every record for private content and approves. With only a
     handful of public requests this is a manual review; never skip it.
   - Only then, in `group_vars/all/vars.yml` set
     `search_gateway_url: "http://127.0.0.1:8095"` and
     `search_gateway_ingest_key: "{{ vault_search_app_ingest_key }}"`, keep the
     read key empty, deploy the app, and run the command above without
     `--dry-run`.
4. Check the index: compare the gateway's `app-requests` count (health) with the
   number of records in the dry run, then edit a test request and check the
   change reaches the index.
5. Enable text search: set
   `search_gateway_read_key: "{{ vault_search_app_read_key }}"` in
   `group_vars/all/vars.yml`, deploy the app, and verify the request list
   text search, search API, feeds and request wizard's similar-request step.
   Hide a message on a test request and check its text no longer appears in
   search results. Check available memory on the VPS after a day.

**Indexing:** saves queue an update of the request's record. Failed updates are
retried for about 6 hours, and the nightly `sync-search-gateway` beat task
(01:30 UTC) catches anything after that; it shares an advisory lock with update
tasks. To remove text sooner, run `sync_search_gateway` by hand.

**Re-sync / full replacement:** run the `manage.py sync_search_gateway` command
from step 3 without `--dry-run` (or wait for the nightly task). It aborts on any
rejected document and uses the gateway's rebuild session, so a failed
replacement leaves the live records searchable.

**Rollback:**

- Text search only: empty `search_gateway_read_key` and deploy the app.
  Browsing keeps working.
- Indexing too: empty all three `search_gateway_*` vars and deploy the app.
  Updates stop, so records left in the gateway go stale until withdrawn or
  re-synced.
- Withdraw the app's records: remove the `app-requests` scope and
  `app-read`/`app-ingest` keys from `roles/search/templates/scopes.yaml.j2`,
  redeploy `--tags search,caddy`, and delete the `app-requests` index in the
  engine (the gateway runbook has no procedure for this).
- Undo the app change: revert the merge on `main` and redeploy. The `unaccent`
  extension can stay.

**Elasticsearch removal** remains a later project (document page search still
needs a privacy review), tracked in `docs/STATUS.md`.

## Outbound circuit breaker alerting

The breaker pings Healthchecks.io (`DJANGO_OUTBOUND_BREAKER_HEALTHCHECKS_URL`,
vault `vault_breaker_healthchecks_url`) hourly via the `report_state` Celery
task (ok when closed, `/fail` when tripped), and also pings on trip and on
close. It emails `MANAGERS` (via Django's default TEM backend) on trip and
close. If the HC check goes down, no hourly ping arrived: check
`froide-celery-beat`/`froide-celery-worker`, then run `report_state` by hand
(one-off manage.py recipe above); a tripped breaker needs admin Release/Discard.

## Outbound FOI mail: the sandbox gate

Outbound FOI mail (`froide.foirequest.smtp.EmailBackend`, hard-coded as the
backend in `send_foi_mail()` at `froide/foirequest/foi_mail.py:57` and as
`CELERY_EMAIL_BACKEND` in `froide/settings.py` — `DJANGO_EMAIL_BACKEND` in
`env.j2` is the plain Django SMTP backend for account/notification mail and is
**not** gated) is gated by `DJANGO_FOI_REAL_BODY_SENDING_ENABLED`
(`infra/ansible/roles/froide/templates/env.j2:31`, a plain tracked template
value — **not** an Ansible Vault secret). **It is currently `true`** — see the
go-live checklist below. While `false`,
`EmailBackend._filter_recipients` (`froide/foirequest/smtp.py:26-44`) drops
any recipient whose domain isn't in
`DJANGO_FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS` (currently
`gingertechie.com,in.publicinformation.ie`, `env.j2:36` — the second entry
lets the practice body be mailed), logging a warning for each drop; if every
recipient on a message gets dropped, the send is silently treated as
successful with nothing actually delivered. Flipping the gate to `true`
returns all recipients unfiltered — the domain allowlist is bypassed
entirely, and every outbound FOI message goes to its real recipient.

The FOI email domain (used for the request's reply-to address) is
`DJANGO_FOI_EMAIL_DOMAIN=in.publicinformation.ie` (`env.j2:28`); the reply-to
(per-request secret address) format is
`<username>.<random-10-chars>@in.publicinformation.ie`
(`froide/foirequest/utils.py:generate_secret_address`, no `FOI_EMAIL_TEMPLATE`
set). The visible From is the fixed `foi@in.publicinformation.ie`.

### Flipping the gate (go-live)

`env.j2` currently says `true`, but no go-live decision is recorded for it
(see the checklist below). To roll back, apply the same
procedure with `true` → `false`. This is a plain edit to a tracked file, not a vault operation:

```bash
# In infra/ansible/roles/froide/templates/env.j2, line 31:
#   DJANGO_FOI_REAL_BODY_SENDING_ENABLED=false
# change to:
#   DJANGO_FOI_REAL_BODY_SENDING_ENABLED=true

git add infra/ansible/roles/froide/templates/env.j2
git commit -m "prod: enable real-body FOI email sending"

cd infra/ansible
ansible-playbook --vault-id default@.vault_pass playbook.yml
```

Get explicit confirmation from whoever is running this immediately before
doing it — it is the point at which real public bodies start receiving real
email, and there is no safe automatic rollback (only re-editing the file
back to `false` and redeploying, which does not un-send anything already
sent).

## Go-live checklist

- [x] Phase P.A base infra deployed, HTTPS smoke test passing
- [x] Phase P.B email cutover deployed (Scaleway TEM SMTP + FOI email domain
      configured, merged to `main` at `da910c6d0`)
- [x] **Phase P.B deliverability spike** — done 2026-07-24 (plan
      `docs/superpowers/plans/2026-07-24-email-inbound-outbound-verification.md`).
      Outbound: `send_foi_mail` from prod to a `gingertechie.com` sandbox
      address — arrived, `Received-SPF: pass`, DKIM `dkim=pass`. Inbound
      round trip: reply → emailconnect.eu webhook (query-string token auth,
      since emailconnect's free tier can't send custom headers) → Celery
      `process_mail` → landed as `DeferredMessage` (expected, since the
      test address isn't a real `FoiRequest`). Also found and fixed along
      the way: `froide-celery-worker` was only consuming Celery's default
      queue, so everything routed to a named queue (`process_mail`,
      `fetch_mail`, etc.) was piling up unconsumed since initial deploy —
      8,726 backlogged `fetch_mail` tasks discovered and safely drained
      (its `expires=60` meant stale ones were auto-discarded, not
      executed).
- [x] **Celery queue-depth monitoring** — done 2026-07-24, so the backlog
      above can't recur silently. `infra/ansible/roles/netdata/` deploys a
      `queuedepth` charts.d module (`redis-cli LLEN <queue>` per Celery
      queue, chart `celery.queue_depth`) plus a Netdata health alarm
      (`celery_queue_depth_<queue>`, warn >200 / crit >1000 pending tasks)
      emailed via the existing `health_alarm_notify.conf` channel.
      `froide-celery-worker`'s `-Q` flag was also corrected to consume all
      queues named in `CELERY_TASK_ROUTES` (`emailsend_bulk`, `ocr`,
      `document`, `convert`, `convert_office` were routed-to but never
      subscribed). Thresholds are a starting guess — revisit after a week
      of real traffic.
- [x] Phase P.C backups (restic to Hetzner Storage Box) + restore drill —
      done. See `docs/BACKUP_RESTORE.md` for the restore procedure and the
      dated drill record proving it works.
- [ ] ⚠️ **UNCONFIRMED** `FOI_REAL_BODY_SENDING_ENABLED` is `true` in `env.j2` — **the
      single go/no-go gate for real outbound mail.** It was set to `true` in commit
      `2190538b5` (2026-08-17, commit message "Initial LLM-generated
      version", bundled with the creation of `AGENTS.md`). The comment
      beside it in `env.j2` still describes the `false` state.
> **OPEN:** the maintainer has not confirmed this was intended. Whether it is
> deployed to the VPS, and the final smoke test below, are not recorded
> anywhere in the repo. Note that the controls aimed at the "bots spamming
> real public bodies" threat (production-hardening Tasks 3–5: outbound
> breaker, request-form bot friction) are not yet built.
- [ ] Final smoke test after the flip: submit one real FOI request via
      `https://foi.publicinformation.ie/` to a real public body's actual FOI
      email (one the sender is prepared to have actually contacted).
      Confirm via `journalctl -u froide-celery-worker` that the send
      succeeded with no `FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS` drop
      warning, that the reply-to address is the request's
      `<username>.<secret>@in.publicinformation.ie`, and that the request's
      public thread renders correctly.
- [x] Historical request seeding — superseded: off-platform requests are
      published one at a time through the `/seed/` web UI
      (`froide/seeding/`, `docs/PUBLISH_FOI_RESPONSES.md`). The
      `seed_historical_requests` command this item used to reference does
      not exist; there is no bulk import path.
- [ ] Search Console / analytics registration (Phase app-subdomain-migration
      Task 8) — external, human-driven. **Confirmed not done** (maintainer,
      2026-07-20). (Statcounter analytics is wired via
      `DJANGO_STATCOUNTER_*` in `env.j2`; Search Console is the open part.)
> **OPEN:** Search Console registration for `foi.publicinformation.ie`.
- [x] `seed_practice_body` has been run (`docs/PRACTICE_BODY.md`)
- [x] `practice-responder` container is up and `curl 127.0.0.1:8090/healthz` (on the host) returns 200
- [x] `DJANGO_PRACTICE_RESPONDER_URL`/`DJANGO_PRACTICE_RESPONDER_TOKEN` are set and match the responder's `WEBHOOK_TOKEN`
- [x] One end-to-end practice request has completed both stages
- [ ] `practice_queue_overdue` alarm is loaded in Netdata — **not yet
      verified.** Deployed via `infra/ansible/roles/netdata/`, but Task
      12 Step 2 (stop the responder with a pending row outstanding,
      confirm the alarm reaches WARN, restart and confirm the queued
      decision sends) was deliberately deferred, not performed, during
      the 2026-07-27 verification pass.
> **OPEN:** live verification of the `practice_queue_overdue` alarm
> (stop responder with a pending row → WARN → restart → queued send).
