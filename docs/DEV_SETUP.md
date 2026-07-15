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

A superuser was created in Phase 0 via `manage.py createsuperuser --noinput`:

- Email: `dave@gingertechie.com`
- Username: `dave`
- Password: `PhaseZeroDev!2026` (local dev only — rotate before this ever touches anything beyond localhost)

## Known Phase 0 decisions (revisit later)

- **Elasticsearch stays in Docker for now.** `django_elasticsearch_dsl` uses a real-time signal processor — removing the container without disabling that app breaks model saves. The Postgres-FTS-vs-Whoosh call is Phase 3's opening spike.
- **App is not containerized.** Matches upstream Froide's own dev docs (venv + pnpm on host, Docker only for stateful services).
- **FoiLaw "Freedom of Information Act 2014" is a placeholder.** Deadline engine (20 working days + Irish public holidays), OIC refusal-ground text, and escalation stages are built out in Phase 2 — see the design spec, §4.
- **Test bodies use `dave+testbodyN@gingertechie.com`.** Real public bodies are never emailed from dev, for any phase (spec §5).
- **Froide was forked to Codeberg, not GitHub** (`publicinformation-ie/froide`), diverging from the plan's original GitHub assumption.
