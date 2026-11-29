# Design

## Context

See `proposal.md` — Why. Current state that shapes the approach:

- `scripts/audit-mobile.mjs` shells out to the Lighthouse CLI per URL, with `DEFAULT_PATHS` holding login-free routes and a `MOBILE_AUDIT_BASE` override. Reports go to `reports/mobile-audit/` (gitignored).
- Lighthouse is driven against Django (`:8000`), not Vite; Vite only serves the assets Django references. The previous change established that the dev server injects CSS through JS and paints unstyled first, which fakes CLS of 0.24–0.57. Real numbers require `pnpm build` + `DEBUG=False` + `runserver --insecure`.
- Login is a server-rendered form: `froide/tests/live/utils.py::do_login` fills `[name=username]` / `[name=password]` and clicks `button.btn.btn-primary[type=submit]`. The session is a Django `sessionid` cookie.
- Local mail is already gated, but only implicitly: `FOI_REAL_BODY_SENDING_ENABLED` defaults to `False` and `FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS` defaults to `[]`, so `froide/foirequest/smtp.py` drops every FOI recipient and returns success. General Django mail defaults to the console backend. Neither is asserted anywhere, and `values.Value` settings can be redirected by env vars without the harness noticing.
- `froide/tests/live/test_accessibility.py` already runs axe over Playwright for public pages; it has no logged-in coverage.
- The dev DB has 4 users and 0 requests: the maintainer's superuser plus three inactive signup leftovers. There is no ordinary-user data to render logged-in pages against.
- The practice responder is loopback-only on the VPS and is not in `compose-dev.yaml`, so no full send/receive round-trip can be exercised locally.

## Goals / Non-Goals

**Goals:**

- Measure the logged-in surface with the same thresholds as the public one, at the same production-build fidelity.
- Make mail safety an enforced property of the audit run rather than a habit.
- Leave a repeatable recipe and a regression test, not just a one-off report.

**Non-Goals:**

- Staff, moderator and Django-admin surfaces. They are a different permission set and not the ordinary user journey; if they need coverage, they get their own change.
- Redesigning logged-in layouts. This fixes violations the audit proves; it does not restyle.
- Chasing performance numbers on `runserver`. It has no gzip and no HTTP/2, so it is a floor; the audit records what it sees and says so.
- Exercising a full send/receive round-trip. The practice responder is not available locally; the audit proves mail *cannot leave*, not that replies arrive.

## Decisions

### 1. Authenticate with a cookie, not a browser, and keep one report pipeline

Authenticated mode logs in over HTTP with a cookie jar (GET the login page for the CSRF token and cookies, POST credentials), reads the resulting `sessionid`, and passes it to Lighthouse as `--extra-headers '{"Cookie": "sessionid=…"}'`.

Alternatives considered:

- **Lighthouse user-flow / Puppeteer script.** More faithful (real navigation, real form submission) but rewrites the report pipeline, needs an explicit `puppeteer-core` dependency, and gives no better audit signal for pages behind a login.
- **Playwright-only audit.** Uses an installed dependency, but loses Lighthouse's CLS and performance metrics, which are the point of the harness.
- **A dedicated Django auth bypass.** Unacceptable: it would be a real bypass shipped in the app.

The cookie approach adds no dependency and no new report format. Login is a plain form POST, so no JS is required; if the form ever stops accepting a plain POST, the fallback is to drive it with the already-available Playwright Python client and keep the rest unchanged.

### 2. A dedicated non-staff audit user, seeded by a guarded dev-only script

`scripts/seed-audit-user.py` creates or resets one ordinary user (`audit@example.com`) with content that renders the logged-in surface: a request to the practice authority with a two-message thread, a completed public request, a draft, and a followed request.

Alternatives considered:

- **The maintainer's superuser.** Not representative (staff menu, admin links, moderation affordances) and mutating a real dev account is a needless risk.
- **Reusing the test factories from a management command.** Imports `froide/*/tests/` into runtime code and couples a dev tool to test internals.
- **A committed Django management command.** Precedent exists (`seed_practice_body`), but this is audit tooling with no product meaning; `scripts/` keeps it beside `audit-mobile.mjs` and out of the app registry.

The script refuses to run unless `settings.DEBUG` is true and `FOI_REAL_BODY_SENDING_ENABLED` is false, and names every object it creates so a second run replaces rather than duplicates them. It also seeds the practice authority first when it is missing — this dev database has 194 public bodies and none of them is the practice one — so the actor does not have to remember a second command.

### 3. Mail safety is an explicit, verified environment — not an inheritance

Authenticated runs use a fixed environment contract:

| Setting | Value |
| --- | --- |
| `DJANGO_FOI_REAL_BODY_SENDING_ENABLED` | `False` |
| `DJANGO_FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS` | empty |
| `DJANGO_EMAIL_BACKEND` | `django.core.mail.backends.filebased.EmailBackend` |
| `DJANGO_EMAIL_FILE_PATH` | `<temp>/audit-mail` |
| `DJANGO_EMAIL_HOST` | empty |

The harness preflights this before auditing: it reads the same settings through `manage.py shell`, fails the run if real FOI sending is enabled or general mail points at a non-local backend, and prints the values it checked. After the run it inspects the mail output directory and the server log for delivery evidence, and reports the check as a pass or fail.

Alternatives considered:

- **Rely on the defaults.** They are correct today but invisible, and every one is a `values.Value` that an exported env var redirects — exactly the failure mode `docs/DEV_SETUP.md` warns about with stale `runserver` processes.
- **Filebased over console.** The console backend proves nothing durable and writes into `runserver` stdout; a file directory is inspectable, count-able, and makes "only these messages exist" a real assertion.
- **Starting the server from the harness.** That would remove the env/process divergence risk entirely, but it duplicates the existing documented run recipe and drags server lifecycle into an audit tool. The divergence risk is instead handled by preflighting in the same shell that starts the server.

The wizard submission targets the seeded practice authority, so the one action that would otherwise name a real Irish public body names a simulation instead.

### 4. Measure against the production build, fixing only what reproduces there

CLS and performance are read from `pnpm build` + `DEBUG=False` + `runserver --insecure`, as in the previous change. Dev-server CLS is treated as noise, so a finding is only fixed if it survives the production build.

### 5. Share one fix location for touch targets

The previous change put the 24 px / 44 px floor in `frontend/styles/components/touch-targets.scss`. New logged-in findings that are about size or spacing go there or into the component partial that owns the element — not into per-page overrides — so the public and logged-in surfaces cannot drift apart.

### 6. Regression coverage lives in the existing axe suite

`froide/tests/live/test_accessibility.py` gains logged-in cases using the existing `do_login` helper and factories, covering the dashboard, my requests, drafts, following, settings, profile and an owned request detail. These run under the Test configuration (locmem mail, no signals), so they are safe by construction and catch drift between audits.

## Risks / Trade-offs

- **Cookie expiry or re-auth mid-run** → log in once per run immediately before auditing; treat a redirect to `/account/login/` in the report as a failed run rather than a passing page.
- **Env/process divergence** (harness preflights one environment, server runs another) → run preflight and server start in the same shell, and print the checked values so they can be compared with `ps eww`.
- **Seeder drift as models change** → the script is dev-only and fails loudly; it is exercised on every authenticated audit run, so drift surfaces fast.
- **Wizard side effects** (request created, Celery tasks run eagerly) → outbound mail is gated and recipients filtered; the request is private and points at the practice authority, and the audit creates exactly one per run.
- **Adding `width`/`height` to wizard images can distort them** → keep the existing sizing class and add intrinsic dimensions only, relying on `max-width: 100%` for responsive behaviour; verify with before/after screenshots at 320–412 px.
- **Logging in for Lighthouse widens what the tool can touch** → authenticated mode is opt-in, credentials come only from env vars, and nothing is stored; the default run is unchanged.

## Migration Plan

No migration and no deploy step: template and stylesheet fixes ship with the normal release. The seeder and authenticated audit mode are local-only tooling. Rollback is reverting the commit; the dev audit user and its content can be deleted independently of the code.

## Open Questions

- Whether `/account/export/` (a file download) and the account deletion confirmation page need audit coverage. Both are destructive or non-HTML; they can be added to the route list later without changing this design.
