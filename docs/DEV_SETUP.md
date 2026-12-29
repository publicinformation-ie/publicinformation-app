# Dev Setup

Froide is forked into this repo (see git history: "Merge okfde/froide fork as app codebase (Phase 0)", merged from `https://codeberg.org/publicinformation-ie/froide.git`). It runs as a native Django app on the host — **not** containerized — with only Postgres+PostGIS and Elasticsearch running in Docker, per Froide's own `compose-dev.yaml`. This mirrors upstream Froide's documented dev workflow; do not add a Dockerfile for the app itself without a deliberate decision to diverge.

## One-time setup

```bash
brew install gdal poppler pango gettext cmake pkg-config uv
corepack enable   # or: npm install -g pnpm, if corepack isn't available in your Node install
uv venv -p 3.13
source .venv/bin/activate
uv sync
prek install
pnpm install
pnpm run build   # only needed for a one-off production-style check; day-to-day dev uses `pnpm run dev` below
```

### GDAL/GEOS library paths (Homebrew macOS)

Django's GIS backend can't find Homebrew's GDAL/GEOS by their default search names. Every `manage.py` invocation (including `runserver`) needs these exported first:

```bash
export GDAL_LIBRARY_PATH=/opt/homebrew/opt/gdal/lib/libgdal.dylib
export GEOS_LIBRARY_PATH=/opt/homebrew/opt/geos/lib/libgeos_c.dylib
export MAGICK_HOME=/opt/homebrew/opt/imagemagick
export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib
```

`MAGICK_HOME` is for `wand`'s ImageMagick binding — without it, `wand` can't find `MagickWand` on Apple Silicon Homebrew paths, and any inbound mail with an attachment fails deep in attachment processing (`can_convert_to_pdf()`). Because that failure happens inside a `transaction.atomic()` block under Celery's eager mode, it's swallowed silently: the webhook still returns `200 OK`, but no `FoiMessage` or `DeferredMessage` ever gets created — it just looks like the mail vanished.

Add these to your shell profile (or a local `.env` if you wire one up later) so you don't have to re-export them every session — `froide/settings.py` already reads the first three from the environment.

`DYLD_FALLBACK_LIBRARY_PATH` lets WeasyPrint find Homebrew's GLib and Pango. Without it, PDF generation (request download packages, message PDFs) fails with `OSError: cannot load library 'libgobject-2.0-0'`. macOS drops `DYLD_*` variables when a command goes through a system binary such as `/bin/sh` or `/usr/bin/make`, so export it in the shell that runs Python; `make test` sets it itself.

## Tests

```bash
make test
```

To run `pytest` directly, export the paths above and compile the German
translations once, and again after a `.po` file changes (`make test` and CI do
this for you). `.mo` files are not in git, and without them tests that rely on
German URLs, such as `test_redaction_urls`, fail.

```bash
python manage.py compilemessages -l de -i node_modules -i .venv
```

The Playwright tests (`froide/tests/live`) use the built frontend in `build/`,
not the Vite dev server. Run `pnpm run build` before them whenever `frontend/`
has changed; with an old bundle they time out looking for page elements.

## Every dev session

```bash
docker compose -f compose-dev.yaml up -d   # Postgres + Elasticsearch
source .venv/bin/activate
export GDAL_LIBRARY_PATH=/opt/homebrew/opt/gdal/lib/libgdal.dylib
export GEOS_LIBRARY_PATH=/opt/homebrew/opt/geos/lib/libgeos_c.dylib
export MAGICK_HOME=/opt/homebrew/opt/imagemagick
export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib
pnpm run dev &                              # Vite dev server (localhost:5173) — required, see below
python manage.py runserver
```

Site: http://localhost:8000/  •  Admin: http://localhost:8000/admin/

**Both `pnpm run dev` and `runserver` must be running together.** Froide's `Dev` configuration sets `FRONTEND_DEBUG = DEBUG = True`, which makes templates look for `build/manifest.dev.json` — a file that only exists while the Vite dev server (`pnpm run dev`) is running. A plain `pnpm run build` (production build, `manifest.json`) is **not** sufficient for `runserver` in `Dev` mode and will 500 every page with "Please build frontend or run frontend dev server". Use `pnpm run build` only if you're deliberately checking the production asset pipeline.

## Database mode (run what production runs, without Elasticsearch)

Production runs with `FROIDE_SEARCH_ENABLED = False`: request listing, the
public body directory, filters, facets and feeds read from Postgres, and
request text search goes through the shared search gateway. To run the same
mode in dev without Elasticsearch, start the normal stack (`docker compose -f
compose-dev.yaml up -d` for Postgres; Elasticsearch may stay stopped, and
`pnpm run dev` + `runserver` are still needed for the frontend), apply
migrations (including `publicbody.0056` which enables Postgres `unaccent`),
then start Django with the flag off:

```bash
export DJANGO_SETTINGS_MODULE=froide.settings
export DJANGO_CONFIGURATION=Dev
export DJANGO_FROIDE_SEARCH_ENABLED=False
export GDAL_LIBRARY_PATH=/opt/homebrew/opt/gdal/lib/libgdal.dylib
export GEOS_LIBRARY_PATH=/opt/homebrew/opt/geos/lib/libgeos_c.dylib
export MAGICK_HOME=/opt/homebrew/opt/imagemagick
export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib
python manage.py migrate
python manage.py runserver
```

`/requests/` and `/entities/` now list from Postgres. Text search needs the
shared gateway; either point the app at a local `publicinformation-search`
gateway on loopback, or leave it unset to see the "Search is unavailable"
notice (and the API/feed 503):

```bash
# Optional, for text search and indexing locally (use local/test keys, never
# production keys in dev):
export DJANGO_SEARCH_GATEWAY_URL=http://127.0.0.1:8095
export DJANGO_SEARCH_GATEWAY_READ_KEY=<local read key>
export DJANGO_SEARCH_GATEWAY_INGEST_KEY=<local ingest key>
```

Run the app's gateway unit tests without Elasticsearch with:

```bash
pytest froide/helper/tests/test_search_disabled.py \
  froide/foirequest/tests/test_database_filters.py \
  froide/foirequest/tests/test_database_requests.py \
  froide/foirequest/tests/test_gateway_search.py \
  froide/publicbody/tests/test_database_search.py \
  froide/publicbody/tests/test_directory_page.py \
  froide/search_gateway/tests
```

The local-gateway round-trip test in `froide/search_gateway/tests/test_local_gateway.py`
is skipped unless `SEARCH_GATEWAY_LOCAL_URL`, `SEARCH_GATEWAY_LOCAL_READ_KEY` and
`SEARCH_GATEWAY_LOCAL_INGEST_KEY` are set (see the test for the three env vars).

## Superuser

A superuser (`dave@gingertechie.com` / username `dave`) was created in Phase 0. Password is not recorded here — if you need to reset it locally:

```bash
python manage.py changepassword dave
```

## Re-seeding public bodies (dev)

Body data (names, FOI emails) comes from the publicinformation-data repo's
published CSV; fix data there, not in the admin. To re-seed dev from a local
copy of that CSV:

```bash
python manage.py seed_ireland_law
python manage.py seed_public_bodies <path/to/public-bodies.csv> \
  --keep-email office-of-the-information-commissioner
```

Add `--dry-run` to see what would change. If your database is far behind the
CSV, the import may stop at a limit; raise it with `--max-body-drop`,
`--max-email-drop` or `--max-email-changes`.

The CSV is authoritative: emails it no longer lists are cleared. In dev,
always pass `--keep-email office-of-the-information-commissioner`. Without it,
the OIC's placeholder `oic-mediator@example.invalid` is replaced with the real
`info@oic.ie`, and test mail could reach the real office.

## Known Phase 0 decisions (revisit later)

- **Elasticsearch stays in Docker for now.** `django_elasticsearch_dsl` uses a real-time signal processor — removing the container without disabling that app breaks model saves. The Postgres-FTS-vs-Whoosh call is Phase 3's opening spike.
- **App is not containerized.** Matches upstream Froide's own dev docs (venv + pnpm on host, Docker only for stateful services).
- **FoiLaw "Freedom of Information Act 2014"** is seeded by `seed_ireland_law` with a 20-working-day deadline, the Act's refusal reasons and the OIC as mediator; Irish public holidays are configured in `froide/settings.py` (helpers in `froide/helper/date_utils.py`). In dev the OIC mediator keeps the non-deliverable placeholder `oic-mediator@example.invalid` (see re-seeding above).
- **Test bodies use `dave+testbodyN@gingertechie.com`.** Real public bodies are never emailed from dev, for any phase (spec §5).
- **Repo hosting:** originally forked to Codeberg (`publicinformation-ie/froide`); moved to GitHub `publicinformation-ie/publicinformation-app` (private) on 2026-12-01. Prod deploys from GitHub via a read-only deploy key; CI is GitHub Actions. The `codeberg` remote is legacy.

## Phase 1: emailconnect webhook (dev)

- DNS (SPF/DKIM for Scaleway TEM, MX + verify TXT for emailconnect.eu, DMARC) is provisioned via Terraform: `infra/terraform/dev-wiring/`. Run `terraform apply` there before anything else in this section; re-run it if DNS ever needs to change instead of hand-editing records on bunny.net.
- The emailconnect.eu domain itself must still be added by hand in their dashboard (no API for that step) — see Task 4 Step 3 of the Phase 1 plan for the one-time click-through.
- Outbound FOI mail goes through Scaleway TEM (`FOI_EMAIL_HOST`/`FOI_EMAIL_PORT`/`FOI_EMAIL_HOST_USER`/`FOI_EMAIL_HOST_PASSWORD` env vars — not recorded here).
- `FOI_EMAIL_DOMAIN=in.publicinformation.ie` — each `FoiRequest.secret_address` is a `...@in.publicinformation.ie` address; that is the reply-to Froide already generates.
- Inbound mail is POSTed by the self-run mail gateway to `/api/emailconnect-webhook/` (no query string). Requests are authenticated by the `X-Webhook-Signature` header: hex HMAC-SHA256 of the raw request body under the per-route secret, checked in constant time against `EMAILCONNECT_WEBHOOK_SIGNING_SECRET` (`DJANGO_EMAILCONNECT_WEBHOOK_SIGNING_SECRET`). An empty setting rejects everything, and unauthenticated requests get 403. There is no query-token auth any more, so nothing secret appears in URLs or access logs.
- Dev tunnel: `ngrok http 8000`, then run `scripts/register_emailconnect_webhook.sh` (needs `EMAILCONNECT_API_KEY`, `EMAILCONNECT_DOMAIN_ID`, `NGROK_URL`, `EMAILCONNECT_WEBHOOK_TOKEN` set (legacy emailconnect.eu flow: Froide no longer accepts `?token=`, so sign requests with the signing secret instead, e.g. through the gateway's local stack)) to register the webhook via emailconnect's API instead of the dashboard form. Re-run it whenever the tunnel restarts — the free-tier ngrok subdomain isn't stable across runs.
- **The registered `webhook_url` must include the full path** (`<NGROK_URL>/api/emailconnect-webhook/`), not just the ngrok host. If the emailconnect.eu dashboard ever shows just the bare ngrok URL, live messages will hit Django's homepage instead of the webhook view (visible as a 302 to `/account/login/` in `runserver`'s access log or ngrok's local inspector at `http://localhost:4040`) — fix it directly in the dashboard or by re-running the registration script.
- **All `values.Value`-backed Django settings (everything below plus `EMAIL_BACKEND`, `ALLOWED_HOSTS`) need a `DJANGO_` prefix on their env var** — e.g. the `FOI_EMAIL_HOST` setting reads from `DJANGO_FOI_EMAIL_HOST`, not `FOI_EMAIL_HOST`. `infra/terraform/dev-wiring/.env.prod` (gitignored) has the corrected names; the plan text in Task 4 Step 4 omitted the prefix. Exception: `GDAL_LIBRARY_PATH`/`GEOS_LIBRARY_PATH`/`MAGICK_HOME` above are read directly via `os.environ`/ctypes, not through `values.Value` — they must stay **unprefixed**.
- **`EMAIL_HOST`/`EMAIL_BACKEND` (general Django mail) is a separate config from `FOI_EMAIL_HOST`/etc. (outbound FOI mail).** `send_foi_mail()` always passes FOI connection kwargs explicitly, but Froide's own notification emails (e.g. "you have a new message on your request", sent via the `message_received` signal in `froide/foirequest/signals.py`, and Django's own account emails like password resets) go through Django's default `EMAIL_HOST`/`EMAIL_PORT`/`EMAIL_HOST_USER`/`EMAIL_HOST_PASSWORD`, which default to an **empty host**. If `DJANGO_EMAIL_BACKEND` is pointed at a real SMTP backend without also setting `DJANGO_EMAIL_HOST` etc., that notification send throws `SMTPServerDisconnected` — see the troubleshooting note below for why that's easy to miss. `.env.prod` now mirrors the FOI Scaleway TEM credentials into the general `DJANGO_EMAIL_*` vars for this reason. **Use `django.core.mail.backends.smtp.EmailBackend` for `DJANGO_EMAIL_BACKEND`, not `froide.foirequest.smtp.EmailBackend`** — the latter is a wrapper with a `FOI_REAL_BODY_SENDING_ENABLED`/`FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS` sandbox gate meant only for outbound mail to real public bodies; pointing general Django mail at it silently drops any account email (password resets, notifications) whose recipient domain isn't on the FOI sandbox allowlist, with no visible error (2026-07-24 incident: admin password reset silently dropped this way).
- See `docs/superpowers/spikes/emailconnect-payload/RESULTS.md` (local-only, gitignored) for why the adapter reconstructs RFC822 from JSON instead of consuming raw mail.

### Troubleshooting: webhook returns 200 but no message ever appears

`Dev` doesn't set `CELERY_TASK_ALWAYS_EAGER`/`CELERY_TASK_EAGER_PROPAGATES` the way `Test` does — `process_mail.delay()` runs synchronously in-process (eager by default), but any exception it raises is swallowed rather than propagated, so `emailconnect_webhook` always returns `200 OK` regardless of what happened inside. Whole thing runs inside one `transaction.atomic()`, so a late failure rolls back everything, not just the step that failed. Symptoms are identical (200 OK, nothing in `FoiMessage` or `DeferredMessage`, nothing in the front-end) for at least three unrelated root causes found so far:

1. **Stale `runserver` process.** Env vars exported in a new terminal (or a newly-edited `.env.prod`) only apply to processes started *after* that point. A `runserver` already running keeps its original environment until restarted — check with `ps eww -p <pid>` (macOS) if in doubt, don't assume a currently-exported var is what the live process actually sees.
2. **Missing `MAGICK_HOME`** — only breaks mail *with* attachments (`can_convert_to_pdf()`), see above.
3. **Missing/mismatched `DJANGO_FOI_EMAIL_DOMAIN`** — falls back to the `values.Value` default `example.com`, so no recipient address matches and the mail lands in `DeferredMessage` with an empty `recipient` field instead of being delivered.
4. **`EMAIL_HOST` unset while `EMAIL_BACKEND` is a real SMTP backend** — see above; this one produces *no* `DeferredMessage` at all (not even an empty-recipient one), since the failure happens after the message is already matched and saved, during the notification-email signal handler.

To actually see the exception instead of guessing: replay the exact captured payload directly against `froide.foirequest.tasks.process_mail()` (not `.delay()`) in `manage.py shell` — ngrok's local inspector (`http://localhost:4040/api/requests/http`) has the raw request/response for any past delivery, including replays.

## Practice public body

`/practice/` sends a request to a fake public body that auto-replies over the real mail pipeline — see `docs/PRACTICE_BODY.md` for what it is and how it's wired. **The full loop cannot be exercised locally**: it depends on the production emailconnect webhook forwarding to the `practice-responder` container over loopback, which only exists on the VPS. Local work on this feature stops at the test suites:

```bash
pytest froide/practice
pytest -c practice-responder/pytest.ini practice-responder/tests
```

## Mobile responsiveness audit

Lighthouse (mobile preset) over the public and logged-in pages, a seeded audit
user, a Playwright overflow check at 320/360/412 px and a local SMTP sink, all
run against a mail-safe local server. The scripts are in `scripts/`
(`audit-mobile.mjs`, `seed-audit-user.py`, `mobile-audit-env.sh`,
`summarize-mobile-audit.mjs`, `mobile-overflow-check.py`, `smtp-sink.py`); the
recipe, the mail-safety contract and the latest results are in
`docs/MOBILE_RESPONSIVENESS_AUDIT.md`.
