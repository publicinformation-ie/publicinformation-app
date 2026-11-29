# Mobile responsiveness audit

This repo audits mobile responsiveness with **Lighthouse** (open source), run
against a **local** server only. It never targets the production host
(`foi.publicinformation.ie`) and it never submits real requests, forms, or
emails.

The requirements it checks are in OpenSpec change
`openspec/changes/mobile-responsiveness-audit/` (spec
`ui/mobile-responsiveness`).

## How it works

- `package.json` has `lighthouse` as a devDependency and a
  `pnpm audit:mobile` script.
- `scripts/audit-mobile.mjs` runs Lighthouse with `--form-factor=mobile`
  (mobile viewport, mobile user agent, touch emulation) against each URL and
  writes HTML + JSON reports to `reports/mobile-audit/` (gitignored).
- The default target is `http://localhost:8000` — the **Django** server, which
  serves the HTML. Vite on `localhost:5173` only serves the JS/CSS assets those
  pages reference, so both must be running.
- `DEFAULT_PATHS` covers the login-free public routes. It holds HTML pages
  only: Lighthouse cannot audit non-HTML responses, so endpoints such as
  `/sitemap.xml` are deliberately excluded.

## Prerequisites

- Chrome/Chromium must be available to Lighthouse. On macOS the script uses
  `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`
  automatically; otherwise set `CHROME_PATH`.
- The dev stack must be running:

  ```bash
  docker compose -f compose-dev.yaml up -d   # Postgres + Elasticsearch
  export GDAL_LIBRARY_PATH=/opt/homebrew/opt/gdal/lib/libgdal.dylib
  export GEOS_LIBRARY_PATH=/opt/homebrew/opt/geos/lib/libgeos_c.dylib
  export MAGICK_HOME=/opt/homebrew/opt/imagemagick
  pnpm run dev &            # Vite on localhost:5173
  python manage.py runserver
  ```

## Running

```bash
pnpm audit:mobile                  # audits DEFAULT_PATHS on localhost:8000
pnpm audit:mobile http://localhost:8000/ http://localhost:8000/requests/
MOBILE_AUDIT_BASE=http://localhost:8000 MOBILE_AUDIT_PATHS="/,/requests/" pnpm audit:mobile
```

Reports are written to `reports/mobile-audit/`. Open the HTML report in a
browser and check **Performance**, **Accessibility**, and **Best Practices**.

## Auditing a production build

The Vite dev server injects CSS through JavaScript instead of a render-blocking
stylesheet, so the first paint can happen before any styling is applied. That
unstyled flash inflates `cumulative-layout-shift` (0.2–0.6) and
`largest-contentful-paint`, and the unbundled module graph inflates
Performance. Neither happens in production, where Caddy gzips a single
stylesheet in `<head>`.

To audit what users actually get, build the frontend and serve it with Django:

```bash
pnpm build
DJANGO_DEBUG=False DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1 \
  python manage.py runserver 8001 --insecure
MOBILE_AUDIT_BASE=http://localhost:8001 pnpm audit:mobile
```

`--insecure` is needed because `DEBUG=False` otherwise stops Django from
serving `/static/`. Even then the local Python server does not gzip and has no
HTTP/2, so Performance stays below the production figure; treat it as a floor,
not the real number.

## Latest results

Production build (`pnpm build`, `DEBUG=False`, Django on `:8000` with the
mail-safe environment below), Lighthouse mobile preset, 2026-11-29, re-run after
the logged-in remediation. The dev database held the audit seed, so `/requests/`
lists the seeded public requests (all addressed to the practice authority).

| Route | Accessibility | Performance | target-size | unsized-images | label-name | CLS |
| --- | --- | --- | --- | --- | --- | --- |
| `/` | 100 | 85 | pass | pass | pass | 0 |
| `/about/` | 100 | 85 | pass | pass | pass | 0 |
| `/terms/` | 100 | 85 | pass | pass | pass | 0 |
| `/privacy/` | 100 | 85 | pass | pass | pass | 0 |
| `/takedown/` | 100 | 92 | pass | pass | pass | 0 |
| `/requests/` | 99 | 92 | pass | pass | pass | 0 |
| `/entity/19/ability-west/` | 100 | 92 | pass | pass | pass | 0 |
| `/jurisdiction/ireland/` | 98 | 92 | pass | pass | pass | 0 |
| `/law/freedom-of-information-act-2014/` | 97 | 92 | pass | pass | pass | 0 |
| `/documents/search/` | 100 | 92 | pass | pass | pass | 0 |
| `/account/login/` | 100 | 92 | pass | pass | pass | 0 |
| `/account/new/` | 100 | 83 | pass | pass | pass | 0 |

`label-name` is Lighthouse's `label-content-name-mismatch`. It reports
`notApplicable` (shown as "pass" above) when no element has both visible text
and a programmatic name — which is the case once no `aria-label` contradicts
visible text. `meta-viewport` passes on every route.

Every page was also checked at 320, 360 and 412 CSS px wide: no horizontal
overflow (`scrollWidth === clientWidth`).

## Remaining findings

- **Performance on the local server is not representative.** The 83–92 above
  comes from `runserver`, which neither gzips nor serves HTTP/2. Production
  serves the same build through Caddy with `encode gzip`. The frontend change
  itself added no requests and no render-blocking work.
- **`heading-order` (moderate) on pages that list requests or cards.** The shared
  request list item (`foirequest/snippets/request_item_inner.html`) titles each
  request with an `<h5>`, and card titles on `/jurisdiction/ireland/` do the
  same, directly after the page `<h2>`. It shows on `/requests/` and the
  logged-in lists. Accessibility stays 97–99. Fixing it means
  `<hN class="h5">` with a level that depends on where the snippet is included,
  which touches every list page; left open because it is moderate, not serious,
  and the axe suite (serious/critical) passes.
- **`/law/freedom-of-information-act-2014/` definition list.** One `<dl>`
  mixes `dt`/`dd` structure axe rejects (`definition-list`); accessibility 97.
- Dev-server-only artefacts (console errors from HMR, cache lifetimes, latency,
  network dependency tree) are out of scope: they do not exist in production.

## Authenticated (logged-in) audit

The harness supports an opt-in authenticated run that audits pages behind the
login wall using the same mobile preset and report format.

### Mail-safe environment contract

Every authenticated run uses:

| Setting | Value |
| --- | --- |
| `DJANGO_FOI_REAL_BODY_SENDING_ENABLED` | `False` |
| `DJANGO_FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS` | empty |
| `DJANGO_EMAIL_BACKEND` | `django.core.mail.backends.filebased.EmailBackend` |
| `DJANGO_EMAIL_FILE_PATH` | `<temp>/audit-mail` |
| `DJANGO_EMAIL_HOST` | empty |
| `DJANGO_FOI_EMAIL_HOST` | `127.0.0.1` |
| `DJANGO_FOI_EMAIL_PORT` | `2525` (nothing needs to listen) |
| `DJANGO_FOI_EMAIL_USE_TLS` | `False` |

`FOI_EMAIL_HOST` must be loopback: Django's SMTP backend opens its connection
*before* the sandbox gate filters recipients, so with the default
`smtp.example.com` a submitted request makes an outbound connection attempt even
though every recipient is then dropped. With loopback and nothing listening the
send fails locally; point it at a local SMTP sink instead to watch the gate log
`Dropped outbound mail to …` and see that no `RCPT TO` reaches the sink.

All of this lives in `scripts/mobile-audit-env.sh`; source it in every shell
that takes part (server, sink, harness, overflow check) so they read the same
settings. It also selects the production frontend build: `DEBUG=False` makes
`FRONTEND_DEBUG` false, so templates read the built manifest instead of Vite,
and `--insecure` lets runserver serve the static files.

The harness preflights these settings through `manage.py shell` before auditing
and refuses to start if real FOI sending is enabled, general mail points at a
remote backend, the file backend has no `EMAIL_FILE_PATH`, or `FOI_EMAIL_HOST`
is not loopback. After the run it checks the mail output directory for
recipients outside the local allowlist.

### Tools

| Script | What it does |
| --- | --- |
| `scripts/mobile-audit-env.sh` | Mail-safe environment above, plus the production-build settings. `source` it; it does not export audit credentials, so `pnpm audit:mobile` stays unauthenticated unless you pass them. |
| `scripts/seed-audit-user.py` | Creates or resets `audit@example.com` / `auditpassword` with a two-message practice request, a completed request, a draft and a followed request, all addressed to the practice authority. Needs `DEBUG` on. Idempotent: replaces only its own users, `audit-*` requests and draft. |
| `scripts/audit-mobile.mjs` (`pnpm audit:mobile`) | Lighthouse harness. Public routes by default; logged-in routes when `MOBILE_AUDIT_AUTH_USER` / `MOBILE_AUDIT_AUTH_PASSWORD` are set. |
| `scripts/summarize-mobile-audit.mjs` | One table from the JSON reports: scores, CLS, the threshold audits and failing accessibility audit ids. Newest report per URL, or `--since <epoch>` for one run. |
| `scripts/mobile-overflow-check.py` | Playwright check at 320/360/412 px: every logged-in page plus follow/unfollow, saving settings/profile/user details, editing a draft and submitting one **non-public** request to the practice authority. Names the elements that overflow. `--no-submit` skips the submission. |
| `scripts/smtp-sink.py` | Local SMTP sink on `127.0.0.1:2525` that logs every command and relays nothing. With it running, a dropped recipient shows as a connection with only `QUIT`, no `RCPT TO`. |

### Running

```bash
# 1. Seed (needs DEBUG on, so in a plain shell) and build the frontend.
DJANGO_SETTINGS_MODULE=froide.settings DJANGO_CONFIGURATION=Dev \
  python scripts/seed-audit-user.py
pnpm build

# 2. Shell A: optional sink, then the server.
source scripts/mobile-audit-env.sh
python scripts/smtp-sink.py &
rm -rf /tmp/audit-mail
python manage.py runserver 8000 --insecure

# 3. Shell B: audits, summary and overflow check.
source scripts/mobile-audit-env.sh
start=$(date +%s)
MOBILE_AUDIT_AUTH_USER=audit@example.com MOBILE_AUDIT_AUTH_PASSWORD=auditpassword \
  pnpm audit:mobile          # logged-in routes + mail check
pnpm audit:mobile            # public routes (no credentials)
node scripts/summarize-mobile-audit.mjs --since "$start"
python scripts/mobile-overflow-check.py

# 4. Confirm the gate: the server log shows "Dropped outbound mail to ..." for
#    the submission, the sink log shows no RCPT TO, /tmp/audit-mail has only
#    local recipients. Re-run the seeder afterwards to remove the submission.
```

The harness resolves same-origin redirects with the session cookie before
auditing, because Chrome does not carry `--extra-headers` cookies across a
redirect: `/account/` is audited as `/account/requests/` and `/account/profile/`
as `/profile/<username>/`. A report that still ends on the login page fails the run.

### Authenticated results

Production build, mail-safe environment above, Lighthouse mobile preset,
2026-11-29, after remediation:

| Route | Accessibility | Performance | target-size | unsized-images | label-name | CLS |
| --- | --- | --- | --- | --- | --- | --- |
| `/account/requests/` (from `/account/`) | 99 | 92 | pass | pass | pass | 0 |
| `/account/drafts/` | 100 | 92 | pass | pass | pass | 0 |
| `/account/following/` | 98 | 85 | pass | pass | pass | 0 |
| `/account/projects/` | 100 | 92 | pass | pass | pass | 0 |
| `/account/subscriptions/` | 100 | 92 | pass | pass | pass | 0 |
| `/account/settings/` | 98 | 84 | pass | pass | pass | 0 |
| `/profile/audit/` (from `/account/profile/`) | 98 | 92 | pass | pass | pass | 0 |
| `/request/audit-practice-request/` | 99 | 77 | pass | pass | pass | 0 |
| `/make-request/draft/<id>/` | 100 | 59 | pass | pass | pass | 0.216 |
| `/make-request/` | 100 | 68 | pass | pass | pass | 0.106 |

`meta-viewport` passes on every route. Every route is below the 0.25 CLS
threshold. The remaining accessibility deductions are the moderate
`heading-order` finding listed under *Remaining findings*.

What the baseline run found, and what changed:

- **`link-name` (serious) on request detail.** On phones the "Send message"
  button hides its only text (`d-none d-sm-inline`), leaving the link nameless.
  It now carries `aria-label` with the same visible text
  (`foirequest/body/body.html`). Generic Froide bug.
- **Horizontal overflow at 320 px on `/profile/<username>/`** (20 px). The
  request list item has a `nowrap` status badge and a text column that cannot
  shrink below "1 month, 1 week ago" (non-breaking spaces). The shared item now
  wraps below `sm` and its text column has `min-width: 0`
  (`components/request-status.scss`, `.request-item`). This also covers the
  public request lists.
- **`/make-request/` returned 500** with seeded data: the seeder created
  requests without `created_at`, and the wizard reads the oldest request's year.
  The seeder now sets realistic dates.
- **Seeded and submitted requests named a real body or were public.** Every
  seeded request now names the practice authority, and the wizard submission
  explicitly chooses "not public" (verified: `public=False`, practice authority).

Logged-in actions driven at 320, 360 and 412 px by
`scripts/mobile-overflow-check.py`, with no horizontal overflow (57 checks): follow and unfollow, save settings, profile and user details, edit
a draft, and submit one non-public request to the practice authority (through the
wizard steps to the sent page). Comments are not checked: `comments` is in
`DISABLED_FEATURES`.

Mail: every run passed the preflight and the post-run check. The request
submission went through the FOI backend to a local SMTP sink. The server log
shows `Dropped outbound mail to practice@in.publicinformation.ie`, and the sink
received no `RCPT TO`. No file was written to the mail directory.

## What this is not

This is an audit tool and a catalogue of findings. It does not send real
requests externally. The fixes for the issues it surfaced live in the same
change, in `frontend/styles/components/touch-targets.scss` and the templates
named in the change's `tasks.md`.
