# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A fork of [Froide](https://github.com/okfde/froide) (Django FOI/transparency portal, upstream German/Austrian) being adapted into **publicinformation.ie** — an Irish FOI request platform ("WhatDoTheyKnow.com for Ireland"). The Froide codebase lives under `froide/` largely unmodified from upstream; Irish-specific work is additive (new apps, settings subclasses, infra) rather than rewriting upstream code, to keep future `git pull` from upstream tractable. The Froide app is served in production at **`https://foi.publicinformation.ie`** (the apex `publicinformation.ie`/`www` is the separate Astro site, CDN-hosted); inbound FOI mail uses `in.publicinformation.ie`.

Read `docs/Goal.md` for the project's objective/constraints (EU-sovereign only, solo/part-time maintainer, small incremental slices) and `docs/DEV_SETUP.md` for this fork's specific dev environment quirks (GDAL/GEOS/ImageMagick env vars on macOS, Vite dev server requirement, emailconnect webhook wiring, common silent-failure modes). Those two files are the primary orientation docs for this fork — read them before `README.md`, which documents upstream Froide's generic setup.

`docs/STATUS.md` is the canonical, tracked index of open/incomplete work — check it first.

Planning history (specs, phase plans, decisions, spike results) lives in `docs/superpowers/`, which is **gitignored (`.gitignore:34`) and exists only on the maintainer's machine** — it is not in the repo, so a fresh clone (or a reviewer) will not have it, and references to `docs/superpowers/...` throughout the tracked docs point at local working notes. Where present, check `docs/superpowers/decisions/` and `docs/superpowers/plans/` for *why* something was built a certain way before assuming it's a bug. Tracked design records live in `docs/*.md` and `openspec/` (current specs in `openspec/specs/`, completed changes in `openspec/changes/archive/`).

### Commit hygiene: keep generic Froide fixes separate

A change that is a **generic Froide fix** (one that would apply to any Froide instance, not just the Irish one) is committed **separately** from Ireland-specific work, even when both are made in the same session. Prefix such commits `fix(upstream):` so they are greppable when a contribution backlog is compiled.

This is the one rule here with an irreversible cost: un-mixing a commit that contains both a generic bugfix and Irish theming means hand-re-authoring the fix against a clean upstream base. An `upstream` remote (fetch-only) tracks `okfde/froide`; see `docs/UPSTREAM_SYNC.md` for the sync runbook and `docs/UPSTREAM_ALIGNMENT.md` for why it is set up this way.

## Commands

```bash
# Backend (from a venv with GDAL_LIBRARY_PATH/GEOS_LIBRARY_PATH/MAGICK_HOME/DYLD_FALLBACK_LIBRARY_PATH exported — see docs/DEV_SETUP.md)
python manage.py runserver         # requires `pnpm run dev` running concurrently (see below)
pytest path/to/test_file.py::TestClass::test_name   # single test
make test                          # ruff check + compile German .mo + pytest --cov froide/
pytest froide/tests/live           # Playwright e2e only (needs `playwright install chromium`)
# (there are no `make testci`/`make testui` targets despite upstream README text)
bash infra/<name>-test/run_test.sh # infra proof harnesses (see Infra below)
ruff check                         # lint
ruff format                        # format

# Frontend
pnpm run dev                       # Vite dev server (localhost:5173) — required alongside runserver in Dev config
pnpm run build                     # production asset build (manifest.json) — NOT sufficient for Dev config runserver
pnpm run lint                      # eslint

# Services
docker compose -f compose-dev.yaml up -d   # Postgres+PostGIS, Elasticsearch only — app itself is not containerized

# i18n / API schema
make messagesde
make openapi                       # regenerates froide/openapi-schema.yaml + frontend TS client
```

Django settings module: `froide.settings`, selected via `DJANGO_CONFIGURATION` (django-configurations) — `Dev`, `Test`, or `Production` (see `froide/settings.py`: `Base` → `Dev`/`TestBase`→`Test`/`SSLSite`+`Base`→`Production`). `Production` mixes in `SSLSite` for secure-cookie/proxy-SSL behavior behind the Caddy reverse proxy used in prod.

## Architecture

**Django app layout**: each `froide/<app>/` is a conventional Django app (models/views/urls/migrations). Upstream apps of note: `foirequest` (the core FOI request/message lifecycle — see `foirequest/tasks.py` for mail processing, `foirequest/foi_mail.py` for `send_foi_mail()` and inbound delivery/deferred-mail handling), `publicbody` (the directory of requestable entities, plus `FoiLaw`/`Jurisdiction`; the Irish law, OIC mediator and bodies are seeded by the fork-added `publicbody` management commands `seed_ireland_law`, `seed_public_bodies`, `seed_ireland_jurisdictions`). Irish deadline rules (20 working days, Irish public holidays in `froide/helper/date_utils.py`) are configured in `froide/settings.py`.

**Fork-only Django apps** (everything else under `froide/` is upstream, possibly patched):

- **`froide/emailconnect_adapter/`** — bridges emailconnect.eu's JSON webhook payload format (mailgateway, self-hosted, now sends the same emailconnect-compatible payload with the same HMAC header) to Froide's expected RFC822 mail pipeline:
  - `views.py`: `emailconnect_webhook` at `/api/emailconnect-webhook/`, authenticated by an HMAC-SHA256 signature over the raw body (`X-Webhook-Signature` header, `EMAILCONNECT_WEBHOOK_SIGNING_SECRET`), compared in constant time; a `?token=` parameter is ignored (`froide/emailconnect_adapter/views.py:33-57`). Caps bodies at 20 MiB, handles the verification handshake, skips the `smoketest@` recipient, short-circuits spam, forwards practice-body mail, and dispatches everything else to Froide's `process_mail` task.
  - `transform.py`: reconstructs RFC822 bytes from the JSON payload (emailconnect doesn't provide raw mail — see `docs/superpowers/spikes/emailconnect-payload/RESULTS.md`, local-only, for why).
  - `classification.py`: spam/bounce classification from payload metadata.
  - `practice_forward.py`: forwards mail for the practice body to the `practice-responder` container over loopback.
- **`froide/practice/`** — the practice public body at `/practice/` (login required, per-user cap, `public=False` forced, excluded from search/directory/API/sitemap/counts). Auto-replies come from the standalone `practice-responder/` container (stdlib Python, no Django). See `docs/PRACTICE_BODY.md`.
- **`froide/seeding/`** — web UI at `/seed/` for publishing FOI requests/responses made off-platform (two-step draft → publish, PDFs must have a text layer, gated on `User.is_trusted`). See `docs/DEV_SEEDING.md` and `docs/PUBLISH_FOI_RESPONSES.md`.
- **`froide/features/`** — one switch for hiding upstream Froide features this site doesn't use: the `DISABLED_FEATURES` setting (Base default, so Dev and Production: `proof`, `comments`, `searchalert`, `team`, `organization`, `foisite`, `oauth_apps`). Three gates enforce it: `DisabledFeatureMiddleware` 404s the feature's views in `process_view` (before login redirects; URLs stay registered so `reverse()` never raises; for features in `SUBCLASS_FEATURES`, `oauth_apps` and `team`, subclasses of those views in other modules are covered too); the team/organization account-menu callbacks are wrapped to return `None`; and the `disabled_features` template variable wraps each feature's markup (`{% if "x" in disabled_features %}{% else %}...{% endif %}`, which fails open if the variable is missing). Proof is additionally gated server-side (`handle_proof_form` and `get_proof_form` ignore uploads). The `Test` config disables nothing, so upstream test suites run unchanged; fork tests opt in via `settings.DISABLED_FEATURES`. To re-enable a feature, remove its name from the setting (env `DJANGO_DISABLED_FEATURES`)—no code or migration changes.

Also fork-added: the takedown/correction page `/takedown/` and the static `/about/`, `/terms/`, `/privacy/` pages (`froide/urls.py`, `froide/templates/`; spec in `openspec/specs/site-content/`).

**Mail flow**: inbound → mailgateway (self-hosted, `mailgateway` repo) HMAC-signed webhook (emailconnect-compatible payload) → `emailconnect_adapter` transforms to RFC822 → `froide.foirequest.tasks.process_mail` (Celery, eager in Dev) → matches `FoiMessage`/`DeferredMessage` by recipient address (`<secret>@in.publicinformation.ie`, driven by `FOI_EMAIL_DOMAIN`). Outbound FOI mail sends via Scaleway TEM through Froide's own `send_foi_mail()`, using `FOI_EMAIL_*` settings and the hard-coded `froide.foirequest.smtp.EmailBackend` (which enforces the `FOI_REAL_BODY_SENDING_ENABLED` / `FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS` sandbox gate — **enabled (`true`) in the prod `env.j2`**, i.e. real bodies are mailed) — deliberately separate from Django's general `EMAIL_*`/`EMAIL_BACKEND` settings (plain Django SMTP backend) used for account/notification emails. See `docs/DEV_SETUP.md` for failure modes where these two mail paths get confused (silent `SMTPServerDisconnected`, swallowed exceptions inside the eager Celery + `transaction.atomic()` combination).

**Infra** (`infra/`): Terraform (local state, gitignored) — `infra/terraform/prod/` holds the Hetzner VPS + data volume and the apex/`www`/`foi` Bunny DNS records; `infra/terraform/dev-wiring/` holds the FOI mail wiring (Scaleway TEM domain, SPF/DKIM/DMARC, `in.publicinformation.ie` MX + emailconnect verify TXT) that production also uses, despite the name. Ansible (`infra/ansible/playbook.yml`, roles run in this order) provisions the production host:
- `base` — UFW (22/80/443), fail2ban sshd jail, SSH key-only (`PermitRootLogin prohibit-password`).
- `docker` — Docker engine.
- `froide` — Postgres/PostGIS, Redis (`requirepass`) and `practice-responder` via `compose-prod.yaml` (all bound to `127.0.0.1`; no Elasticsearch in production — `Production` sets `FROIDE_SEARCH_ENABLED = False`, while dev/test/CI still use it); app checkout from GitHub (`publicinformation-ie/publicinformation-app`, private) via a read-only deploy key in `/etc/froide-deploy`, `uv sync`, frontend build, `.env` from `env.j2` + vault, migrate, collectstatic, systemd units `froide-gunicorn`, `froide-celery-worker`, `froide-celery-beat` (app runs on the host, not in Docker); tag `seed-public-bodies` re-seeds bodies.
- `caddy` — TLS via Bunny DNS-01, reverse proxy to gunicorn, X-Accel protected media, Bunny trusted-proxy refresh timer, fail2ban `caddy-abuse` jail.
- `netdata` — metrics on `127.0.0.1:19999`, Celery queue-depth and practice-queue alarms, email via msmtp/TEM.
- `backup` — nightly restic of Postgres + media to a Hetzner Storage Box (`docs/BACKUP_RESTORE.md`).
- `news` — the publicinformation-news job: isolated Docker network, `news-pass` timer, monthly state copy (`infra/ansible/roles/news/README.md`; proofs `infra/news-network-test`, `infra/news-role-test`).

`infra/*-test/` are local proof harnesses for security-review findings, run with `bash infra/<dir>/run_test.sh`: `caddy-xaccel-test` (F1 protected media), `binary-pinning-test` (F3 checksum-pinned uv/restic), `backup-script-test` (F4/F5 no plaintext dump/no secrets on argv, failure modes, template parity), `redis-auth-test` (F6 Redis `requirepass`). Ansible role handlers matter here: restart handlers must actually restart the service, not just `daemon_reload` — this has bitten past sessions (see git log for fixes).

**Frontend**: Vite + Vue 3 build (`frontend/javascript/`, `frontend/styles/`) feeding Django templates via Froide's own manifest-reading template tags (`froide/helper/templatetags/frontendbuild.py`), which look up `build/manifest.json` (prod) or `build/manifest.dev.json` (Vite dev server, `FRONTEND_DEBUG=True` in `Dev` config). `openapi-ts` generates a typed frontend client from `froide/openapi-schema.yaml` (DRF spectacular) — regenerate both together via `make openapi`.
