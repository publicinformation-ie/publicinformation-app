# AGENTS.md

Fork of [Froide](https://github.com/okfde/froide) (Django FOI portal) adapted into
**publicinformation.ie** — Irish FOI ("WhatDoTheyKnow for Ireland"). Upstream code
under `froide/` is largely unmodified; Irish work is additive (new apps, settings
subclasses, `infra/`). Read `docs/Goal.md` and `docs/DEV_SETUP.md` first — they are
the orientation docs, not `README.md`. Open/incomplete work is indexed in
`docs/STATUS.md`. Planning history lives in `docs/superpowers/{decisions,plans}`,
which is **gitignored and local to the maintainer's machine only** — not in the repo.
Production app hostname: `foi.publicinformation.ie` (apex is the separate Astro site).
What peer repos and external apps can integrate with (request links, REST API, OAuth,
feeds, gaps) is in `docs/INTEGRATION.md` — update it when an interface changes.

## Commands

```bash
# Export before ANY manage.py invocation (macOS Homebrew; unprefixed — read via os.environ/ctypes)
export GDAL_LIBRARY_PATH=/opt/homebrew/opt/gdal/lib/libgdal.dylib
export GEOS_LIBRARY_PATH=/opt/homebrew/opt/geos/lib/libgeos_c.dylib
export MAGICK_HOME=/opt/homebrew/opt/imagemagick
export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib   # WeasyPrint; `make test` sets it itself

docker compose -f compose-dev.yaml up -d   # Postgres+PostGIS + Elasticsearch only; app runs on host
pnpm run dev &                             # Vite (localhost:5173) — REQUIRED alongside runserver
python manage.py runserver                 # Dev needs manifest.dev.json (FRONTEND_DEBUG=True)

make test                    # ruff check + compile German .mo + pytest --cov froide/
python manage.py compilemessages -l de -i node_modules -i .venv   # once before direct pytest
pytest path/test.py::Class::test_name   # single test (addopts: --reuse-db)
pytest froide/tests/live     # Playwright e2e (needs: playwright install chromium)
ruff check / ruff format / pnpm run lint
make openapi                 # regenerates froide/openapi-schema.yaml + frontend TS client
```

## Environment gotchas (fail silently)

- Missing `MAGICK_HOME` silently drops inbound mail *with attachments* (webhook 200 OK,
  nothing saved — exception swallowed inside `transaction.atomic()` under eager Celery).
- Two separate mail configs: `FOI_EMAIL_*` (outbound FOI via Scaleway TEM) vs `EMAIL_*`
  (Django general mail). Use `django.core.mail.backends.smtp.EmailBackend`, NOT
  `froide.foirequest.smtp.EmailBackend` (sandbox gate silently drops account emails).
- `values.Value` settings need `DJANGO_` prefix on env vars (`DJANGO_FOI_EMAIL_HOST`,
  not `FOI_EMAIL_HOST`); the GDAL/GEOS/MAGICK vars above are the exception.
- Settings: `froide.settings` via `DJANGO_CONFIGURATION` (`Dev`/`Test`/`Production`).

## Commit hygiene

Generic Froide fixes (apply to any instance) commit separately from Ireland work, prefix
`fix(upstream):`. `upstream` (okfde/froide) remote is fetch-only. See `docs/UPSTREAM_SYNC.md`.

## Architecture

- Fork-only Django apps (see `CLAUDE.md` for detail):
  - `froide/emailconnect_adapter/` — JSON webhook from the mail gateway
    (`POST /api/emailconnect-webhook/`, HMAC-SHA256 of the body in
    `X-Webhook-Signature`; see `docs/INBOUND_MAIL.md`) → RFC822 →
    `foirequest.tasks.process_mail`; inbound matches by recipient
    `<secret>@in.publicinformation.ie` (`FOI_EMAIL_DOMAIN`).
  - `froide/practice/` — `/practice/` practice public body (replies from the
    `practice-responder/` container). `docs/PRACTICE_BODY.md`.
  - `froide/seeding/` — `/seed/` web UI for publishing off-platform FOI responses.
    `docs/DEV_SEEDING.md`.
- Infra: `infra/ansible` roles `base`, `docker`, `froide`, `caddy`, `netdata`, `backup`;
  `infra/terraform/{prod,dev-wiring}`; `infra/*-test/run_test.sh` proof harnesses.
  See `docs/PRODUCTION_DEPLOY.md`.
- Frontend: Vite + Vue 3 (`frontend/`) feeding templates via manifest tags.

## Test quirks

- `pytest` uses `DJANGO_CONFIGURATION=Test` + `--reuse-db`; needs Postgres (compose-dev)
  up. `Test` disables the ES signal processor, so Elasticsearch is optional for unit tests.
