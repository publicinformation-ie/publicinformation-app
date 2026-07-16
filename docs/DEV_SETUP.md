# Dev Setup

Froide is forked into this repo (see git history: "Merge okfde/froide fork as app codebase (Phase 0)", merged from `https://codeberg.org/publicinformation-ie/froide.git`). It runs as a native Django app on the host — **not** containerized — with only Postgres+PostGIS and Elasticsearch running in Docker, per Froide's own `compose-dev.yaml`. This mirrors upstream Froide's documented dev workflow; do not add a Dockerfile for the app itself without a deliberate decision to diverge.

## One-time setup

```bash
brew install gdal poppler cmake pkg-config uv
corepack enable   # or: npm install -g pnpm, if corepack isn't available in your Node install
uv venv -p 3.13
source .venv/bin/activate
uv sync
prek install
pnpm install
pnpm run build   # only needed for a one-off production-style check; day-to-day dev uses `pnpm run dev` below
```

### GDAL/GEOS library paths (Homebrew macOS)

Django's GIS backend can't find Homebrew's GDAL/GEOS by their default search names. Every `manage.py` invocation (including `runserver`) needs these two exported first:

```bash
export GDAL_LIBRARY_PATH=/opt/homebrew/opt/gdal/lib/libgdal.dylib
export GEOS_LIBRARY_PATH=/opt/homebrew/opt/geos/lib/libgeos_c.dylib
```

Add these to your shell profile (or a local `.env` if you wire one up later) so you don't have to re-export them every session — `froide/settings.py` already reads both from the environment.

## Every dev session

```bash
docker compose -f compose-dev.yaml up -d   # Postgres + Elasticsearch
source .venv/bin/activate
export GDAL_LIBRARY_PATH=/opt/homebrew/opt/gdal/lib/libgdal.dylib
export GEOS_LIBRARY_PATH=/opt/homebrew/opt/geos/lib/libgeos_c.dylib
pnpm run dev &                              # Vite dev server (localhost:5173) — required, see below
python manage.py runserver
```

Site: http://localhost:8000/  •  Admin: http://localhost:8000/admin/

**Both `pnpm run dev` and `runserver` must be running together.** Froide's `Dev` configuration sets `FRONTEND_DEBUG = DEBUG = True`, which makes templates look for `build/manifest.dev.json` — a file that only exists while the Vite dev server (`pnpm run dev`) is running. A plain `pnpm run build` (production build, `manifest.json`) is **not** sufficient for `runserver` in `Dev` mode and will 500 every page with "Please build frontend or run frontend dev server". Use `pnpm run build` only if you're deliberately checking the production asset pipeline.

## Superuser

A superuser (`dave@gingertechie.com` / username `dave`) was created in Phase 0. Password is not recorded here — if you need to reset it locally:

```bash
python manage.py changepassword dave
```

## Known Phase 0 decisions (revisit later)

- **Elasticsearch stays in Docker for now.** `django_elasticsearch_dsl` uses a real-time signal processor — removing the container without disabling that app breaks model saves. The Postgres-FTS-vs-Whoosh call is Phase 3's opening spike.
- **App is not containerized.** Matches upstream Froide's own dev docs (venv + pnpm on host, Docker only for stateful services).
- **FoiLaw "Freedom of Information Act 2014" is a placeholder.** Deadline engine (20 working days + Irish public holidays), OIC refusal-ground text, and escalation stages are built out in Phase 2 — see the design spec, §4.
- **Test bodies use `dave+testbodyN@gingertechie.com`.** Real public bodies are never emailed from dev, for any phase (spec §5).
- **Froide was forked to Codeberg, not GitHub** (`publicinformation-ie/froide`), diverging from the plan's original GitHub assumption.

## Phase 1: emailconnect webhook (dev)

- DNS (SPF/DKIM for Scaleway TEM, MX + verify TXT for emailconnect.eu, DMARC) is provisioned via Terraform: `infra/terraform/dev-wiring/`. Run `terraform apply` there before anything else in this section; re-run it if DNS ever needs to change instead of hand-editing records on bunny.net.
- The emailconnect.eu domain itself must still be added by hand in their dashboard (no API for that step) — see Task 4 Step 3 of the Phase 1 plan for the one-time click-through.
- Outbound FOI mail goes through Scaleway TEM (`FOI_EMAIL_HOST`/`FOI_EMAIL_PORT`/`FOI_EMAIL_HOST_USER`/`FOI_EMAIL_HOST_PASSWORD` env vars — not recorded here).
- `FOI_EMAIL_DOMAIN=in.publicinformation.ie` — each `FoiRequest.secret_address` is a `...@in.publicinformation.ie` address; that is the reply-to Froide already generates.
- Inbound replies arrive via emailconnect.eu's webhook, POSTed to `/api/emailconnect-webhook/<EMAILCONNECT_WEBHOOK_TOKEN>/`. The token is the only inbound authenticity check (emailconnect's current plan does not sign requests) — treat it as a secret, generate a fresh one per environment.
- Dev tunnel: `ngrok http 8000`, then run `scripts/register_emailconnect_webhook.sh` (needs `EMAILCONNECT_API_KEY`, `EMAILCONNECT_DOMAIN_ID`, `NGROK_URL`, `EMAILCONNECT_WEBHOOK_TOKEN` set) to register the webhook via emailconnect's API instead of the dashboard form. Re-run it whenever the tunnel restarts — the free-tier ngrok subdomain isn't stable across runs.
- **The registered `webhook_url` must include the full path** (`<NGROK_URL>/api/emailconnect-webhook/<token>/`), not just the ngrok host. If the emailconnect.eu dashboard ever shows just the bare ngrok URL, live messages will hit Django's homepage instead of the webhook view (visible as a 302 to `/account/login/` in `runserver`'s access log or ngrok's local inspector at `http://localhost:4040`) — fix it directly in the dashboard or by re-running the registration script.
- **All `values.Value`-backed Django settings (everything below plus `EMAIL_BACKEND`, `ALLOWED_HOSTS`) need a `DJANGO_` prefix on their env var** — e.g. the `FOI_EMAIL_HOST` setting reads from `DJANGO_FOI_EMAIL_HOST`, not `FOI_EMAIL_HOST`. `infra/terraform/dev-wiring/.env.prod` (gitignored) has the corrected names; the plan text in Task 4 Step 4 omitted the prefix.
- See `docs/superpowers/spikes/emailconnect-payload/RESULTS.md` for why the adapter reconstructs RFC822 from JSON instead of consuming raw mail.

### PDF attachment tests need ImageMagick

Running the adapter's integration test locally (the PDF attachment check) needs:

```bash
export MAGICK_HOME=/opt/homebrew/opt/imagemagick
```

Flagged during Task 3's implementation; add this alongside the other Homebrew library-path exports in the "One-time setup" section above if it isn't already there.
