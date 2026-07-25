# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A fork of [Froide](https://github.com/okfde/froide) (Django FOI/transparency portal, upstream German/Austrian) being adapted into **publicinformation.ie** — an Irish FOI request platform ("WhatDoTheyKnow.com for Ireland"). The Froide codebase lives under `froide/` largely unmodified from upstream; Irish-specific work is additive (new apps, settings subclasses, infra) rather than rewriting upstream code, to keep future `git pull` from upstream tractable.

Read `docs/Goal.md` for the project's objective/constraints (EU-sovereign only, solo/part-time maintainer, small incremental slices) and `docs/DEV_SETUP.md` for this fork's specific dev environment quirks (GDAL/GEOS/ImageMagick env vars on macOS, Vite dev server requirement, emailconnect webhook wiring, common silent-failure modes). Those two files are the primary orientation docs for this fork — read them before `README.md`, which documents upstream Froide's generic setup.

Planning history (specs, phase plans, decisions, spike results) lives in `docs/superpowers/` — check `docs/superpowers/decisions/` and `docs/superpowers/plans/` for *why* something was built a certain way before assuming it's a bug.

### Commit hygiene: keep generic Froide fixes separate

A change that is a **generic Froide fix** (one that would apply to any Froide instance, not just the Irish one) is committed **separately** from Ireland-specific work, even when both are made in the same session. Prefix such commits `fix(upstream):` so they are greppable when a contribution backlog is compiled.

This is the one rule here with an irreversible cost: un-mixing a commit that contains both a generic bugfix and Irish theming means hand-re-authoring the fix against a clean upstream base. An `upstream` remote (fetch-only) tracks `okfde/froide`; see `docs/UPSTREAM_SYNC.md` for the sync runbook and `docs/UPSTREAM_ALIGNMENT.md` for why it is set up this way.

## Commands

```bash
# Backend (from a venv with GDAL_LIBRARY_PATH/GEOS_LIBRARY_PATH/MAGICK_HOME exported — see docs/DEV_SETUP.md)
python manage.py runserver         # requires `pnpm run dev` running concurrently (see below)
pytest path/to/test_file.py::TestClass::test_name   # single test
make test                          # ruff check + pytest --cov froide/
make testci                        # unit/integration only
make testui                        # Playwright e2e only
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

**Django app layout**: each `froide/<app>/` is a conventional Django app (models/views/urls/migrations). Upstream apps of note: `foirequest` (the core FOI request/message lifecycle — see `foirequest/tasks.py` for mail processing, `foirequest/foi_mail.py` for deferred-mail handling), `publicbody` (the directory of requestable entities), `foisite` (per-country FOI law config — Ireland's is currently a placeholder, see `docs/DEV_SETUP.md`).

**`froide/emailconnect_adapter/`** — the one Irish-specific Django app, bridging emailconnect.eu's JSON webhook payload format to Froide's expected RFC822 mail pipeline:
- `views.py`: `emailconnect_webhook` — bearer-token-authenticated endpoint at `/api/emailconnect-webhook/<token>/`, handles verification handshake, spam short-circuit, and dispatches to Froide's `process_mail` task.
- `transform.py`: reconstructs RFC822 bytes from the JSON payload (emailconnect doesn't provide raw mail — see `docs/superpowers/spikes/emailconnect-payload/RESULTS.md` for why).
- `classification.py`: spam/bounce classification from payload metadata.

**Mail flow**: inbound → emailconnect.eu webhook → `emailconnect_adapter` transforms to RFC822 → `froide.foirequest.tasks.process_mail` (Celery, eager in Dev) → matches `FoiMessage`/`DeferredMessage` by recipient address (`<secret>@in.publicinformation.ie`, driven by `FOI_EMAIL_DOMAIN`). Outbound FOI mail sends via Scaleway TEM through Froide's own `send_foi_mail()`, using `FOI_EMAIL_*` settings — deliberately separate from Django's general `EMAIL_*`/`EMAIL_BACKEND` settings used for account/notification emails. See `docs/DEV_SETUP.md` for failure modes where these two mail paths get confused (silent `SMTPServerDisconnected`, swallowed exceptions inside the eager Celery + `transaction.atomic()` combination).

**Infra** (`infra/`): Terraform manages DNS/TEM/email provisioning (`infra/terraform/dev-wiring/` for dev, `infra/terraform/prod/` for production — Bunny.net DNS, Scaleway TEM). Ansible (`infra/ansible/roles/`) provisions the production host: `base` (host hardening), `docker`, `caddy` (TLS via Bunny DNS-01, reverse-proxies to gunicorn), `froide` (app deploy — code sync, migrate, collectstatic, service restart). Ansible role handlers matter here: restart handlers must actually restart the service, not just `daemon_reload` — this has bitten past sessions (see git log for fixes).

**Frontend**: Vite + Vue 3 build (`frontend/javascript/`, `frontend/styles/`) feeding Django templates via Froide's own manifest-reading template tags (`froide/helper/templatetags/frontendbuild.py`), which look up `build/manifest.json` (prod) or `build/manifest.dev.json` (Vite dev server, `FRONTEND_DEBUG=True` in `Dev` config). `openapi-ts` generates a typed frontend client from `froide/openapi-schema.yaml` (DRF spectacular) — regenerate both together via `make openapi`.
