# Project status and open work

**Audited 2026-11-16, updated 2026-12-23** against code, `infra/` and git history on branch
`prod-hardening`. This is the canonical, **tracked** index of incomplete
work. Detailed plans, specs and the July security review live in
`docs/superpowers/`. That directory is **gitignored**, so it exists only on the
maintainer's machine; each file there now starts with a
`Status (audited 2026-11-16)` banner. Anything below that cites a
`superpowers/` file is summarised here so a reviewer working from a clone
still sees it.

Status key: ✅ done · 🟡 partial · ❌ open · ⏸️ deferred · ⚠️ needs a maintainer decision

---

## 1. Resolve before the security review

| # | Item | Status | Evidence / action |
|---|---|---|---|
| D1 | **Real outbound FOI mail gate is ON.** `DJANGO_FOI_REAL_BODY_SENDING_ENABLED=true` in `env.j2`. | ✅ | Confirmed intentional by the maintainer 2026-12-01; `env.j2` comment corrected. |
| D2 | **Webhook token is written to logs (F2 regressed).** The inbound webhook authenticates with `?token=` (`froide/emailconnect_adapter/views.py:37`, commit `2452a6409`). Caddy writes JSON access logs that include the full URI, with no redaction (`infra/ansible/roles/caddy/templates/Caddyfile.j2:29-36`, 14 rolls kept), so the token is on the prod disk and also passes through the CDN. | ✅ | Resolved 2026-11-18 (webhook signature cutover). |
| D3 | **Webhook tests are stale.** `froide/emailconnect_adapter/tests/test_views.py` still sends `Authorization: Bearer …`, so these tests fail against the query-string implementation. The `EMAILCONNECT_WEBHOOK_TOKEN` comment in `froide/settings.py` also still describes header auth. | ✅ | Resolved 2026-11-18 (webhook signature cutover). |
| D4 | **Hardening work is merged.** `main` was fast-forwarded to `prod-hardening` and pushed. | ✅ Resolved | None. |
| D5 | **Security contact.** `SECURITY.md` previously pointed at upstream FragDenStaat. It has been rewritten, but there is still no dedicated security address or `security.txt`. | ❌ | Choose a contact. |

## 2. July 2026 security review (findings F1–F12)

Source: `docs/superpowers/reviews/2026-07-17-phaseP-security-review.md` (local only).

| ID | Sev | Status | Evidence |
|---|---|---|---|
| F1 | Critical | ✅ | Direct `/protected/*` gets a 403; protected media is served only via an X-Accel intercept (`Caddyfile.j2`). Test harness: `infra/caddy-xaccel-test/` |
| F2 | High | ❌ **reopened** | See D2 |
| F3 | High | ✅ | Downloads of uv, Caddy and restic are checksum-pinned; pnpm is pinned by sha512 in `package.json`. Harness: `infra/binary-pinning-test/` |
| F4 | Medium | ✅ | `RESTIC_PASSWORD_FILE` (`backup.sh.j2`); no inline secrets |
| F5 | Medium | ✅ | `pg_dump \| gzip \| restic --stdin`, so no plaintext dump is written to disk. Harness: `infra/backup-script-test/` |
| F6 | Medium | ✅ | Redis `requirepass`; Elasticsearch is loopback-only (accepted risk). Harness: `infra/redis-auth-test/` |
| F7 | Low | ❌ | Storage Box host key is trusted on first use via `ssh-keyscan` (`infra/ansible/roles/backup/tasks/main.yml`). The backups spec claims it is "pinned". |
| F8 | Low | ❌ | A single, broadly-scoped Bunny API key is given to Caddy for DNS-01 (`Caddyfile.j2`); since H9 the same key also lets fail2ban edit the foi pull-zone block list (`/etc/fail2ban/bunny-api.key`, root 0600) |
| F9 | Low | ❌ | The `infra/terraform/prod` and `dev-wiring` roots both write to the apex DNS zone, and no ownership boundary is documented |
| F10 | Low | ❌ | UFW allows SSH from anywhere (`infra/ansible/roles/base/tasks/main.yml`) |
| F11 | Info | ❌ live | The gate is on (D1), but the sandbox allowlist (`env.j2`) still includes a personal test domain |
| F12 | Info | ✅ mostly | The runbook is correct; older plan text is stale |

## 3. Production hardening (Nov 2026, in progress)

Source: `docs/superpowers/specs/2026-11-15-production-hardening-design.md` and
`…/plans/2026-11-15-production-hardening.md` (local only).

| # | Item | Status |
|---|---|---|
| H1 | Real visitor IP: Caddy overwrites `X-Forwarded-For` | ✅ `6210cb8c1`. Observed on prod 2026-11-19 with marked probes and the Caddy JSON log: Bunny overwrites both client-sent `X-Forwarded-For` and `X-Real-Ip` with the real visitor IP (spoofed `192.0.2.x` values never arrive). Caddy's `client_ip` = the visitor, and `header_up X-Forwarded-For {client_ip}` passes that single value to Django. Live Caddy log is `access.log.1`. |
| H2 | Restrict 80/443 to Bunny edge IPs. Today the origin is reachable directly, including plain HTTP on :80. | ✅ Deployed 2026-11-18 (race fix 1c6bff84b); verified on prod |
| H3–H4 | Global outbound FOI circuit breaker, plus throttle alerts | ✅ Deployed 2026-11-18 (`da2cefb1b`). Verified: migration applied, limits 20/100, no tripped state, `release_held_messages` registered, services active. Alerting now uses Healthchecks.io state pings plus Django mail over TEM (replaced msmtp, which the `froide` user could not read). |
| H5 | Bot friction on request creation. Revised: no new mechanism (adding `SpamProtectionMixin` to `RequestForm` would duplicate existing defences and break logged-in submission). | ✅ Pinned by tests 2026-11-19 (`froide/foirequest/tests/test_request_spam_protection.py`): honeypot, 5s timing, awaiting-confirmation (nothing mailed to the body), per-IP signup limit (6 allowed, 7th blocked), XFF last-entry IP keying. Logged-in throttle was already pinned in `test_request.py`. Per-IP counting uses `get_client_ip()` (last `X-Forwarded-For` entry, else `REMOTE_ADDR`), not the `REMOTE_ADDR` rewrite of `XForwardedForMiddleware` (which is not installed); correct only because Caddy overwrites XFF (H1). |
| H6 | Webhook auth: header/HMAC (`X-Webhook-Signature`), and stop logging `verification_token` at WARNING (`emailconnect_adapter/views.py`, `practice-responder/practice_responder/app.py`) | ✅ Deployed 2026-11-18 (Task 6): signature-only auth (`X-Webhook-Signature`, HMAC-SHA256 of the raw body), token removed from URL/settings/env/vaults, Caddy redacts `token` and the signature header, new secret rotated in both vaults. Old rolled logs still hold the dead token, so they are harmless. |
| H7 | Security headers: `SecurityMiddleware` added (`0f66db9b9`, upstream fix); Production sends HSTS 3600s, nosniff, strict-origin-when-cross-origin referrer, COOP same-origin, report-only CSP (reports go to Bugsink since H8), SameSite=Lax cookies (`fcbd215d2`). Deployed and verified via Bunny 2026-11-19. Follow-up: raise HSTS to 1 year | ✅ |
| H8 | Self-hosted Bugsink 2.6.3 at `bugsink.publicinformation.ie` (Bunny-accelerated, loopback container, SQLite, nightly restic snapshot). App reports via sentry-sdk with client-side PII scrubbing (`froide/error_reporting.py`); CSP report-only violations go to Bugsink. Netdata alarm on sustained egress. Deployed and verified 2026-11-19: test events stored with no PII, test CSP report ingested, backup snapshot `froide-prod-bugsink` ok. See `docs/runbooks/cost-and-uptime-alerts.md`. Uptime: root timer every 5 min curls the site via Bunny and pings Healthchecks.io (`/fail` on error; check period 1h, grace 4h). Production beat no longer runs the dead IMAP `fetch-mail` poll (`e7e8e6a50`). Open: manual Scaleway/Bunny billing alerts | 🟡 |
| H9 | fail2ban fixed (`89a8821be`, deployed 2026-11-19). Logrotate rule for the Caddy log removed (it orphaned `access.log`; Caddy's own `roll_*` rotates now) and Caddy restarted, so the jail reads the live file; jail forced to `backend = polling` (Debian's `[DEFAULT]` systemd backend had silently ignored `logpath`). `caddy-abuse` keys on `client_ip` only: 429s, POSTs to `/account/(login|signup|reset)/`, 403s on `/account/` and `/protected/`; 10 hits/10 min bans for 1 h. Bans go to the Bunny pull-zone block list (zone 6353547) via `/usr/local/bin/fail2ban-bunny-block`, not the host firewall. Never-ban: static `ignoreip` (loopback, host, mail gateway 46.62.250.157 / 167.235.79.12 / 2a01:4f9:c013:62da::1) plus an `ignorecommand` reading the live Bunny edge list; the ban script re-checks and fails closed. Base `[DEFAULT]` `ignoreip` protects the gateway in the sshd jail; sshd jail changes now restart fail2ban. Bugsink is excluded on purpose (no access log, own login). Verified on prod: a test IP was banned into Bunny `BlockedIps` and removed on unban; gateway and Bunny edge lines ignored; forced bans of both never reached Bunny; 3 months of real log produce no ban. Harness: `bash infra/fail2ban-test/run_test.sh` | ✅ |
| — | Done 2026-12-01 (merged to `main`): GitHub Actions CI, ruff `S`, pip-audit, `pnpm audit --prod`, gitleaks history scan, `make ci` (see `docs/CI.md`; Dependabot covers the Renovate role). Open: remaining dependency advisories needing major bumps (post upstream sync), see `docs/CI.md` | 🟡 |
| — | Deferred: axe, ansible-lint/tflint, weekly ZAP, Bunny origin secret header, load testing, stricter HSTS/CSP | ⏸️ Deferred |

## 4. Security-relevant gaps between docs and code (found during this audit)

These are not yet verified by tests. Treat them as leads for the reviewer.

- **Signup bypass:** the signup holding page blocks only `/account/signup/`. Submitting a request anonymously (`NewUserForm` in `froide/foirequest/views/make_request.py`, form in `froide/account/forms.py`) still creates accounts.
- **Practice body caps (probable):** the practice body is `confirmed=True`, so posting its id to the normal `/make-request/` flow may bypass the per-user cap of 3 and the forced `public=False`. The responder's reply-domain allowlist and hourly limit still apply.
- **Practice responder reply target:** it is taken from the "Reply To:" line in the message body, but limited to `*@in.publicinformation.ie`.
- **Publish-response web UI:** it is gated on `is_trusted`. Unlike the retired CLI, it does not refuse superusers; that rule is documented as convention only.
- **Backups anti-tamper:** the Storage Box snapshot plan is a console setting, and nothing in the repo shows it is enabled.
- **Netdata** has no auth of its own; access relies on SSH tunnelling.
- **OAuth app self-registration is still open (found 2026-12-11):** the `oauth_apps` feature flag blocks only views under `oauth2_provider.views.application.` (`froide/features/utils.py:9`, `froide/features/middleware.py:10-19`). `/account/applications/register/` and `/account/applications/<pk>/update/` resolve to `froide/account/oauth_urls.py:70-75,82-101`, so any logged-in user can register an OAuth client in prod. The test checks only the list page (`froide/features/tests/test_features.py:71`). See `docs/INTEGRATION.md` IF-03 / G-09.
- **Create-request API checks less than the web form (found 2026-12-11):** `POST /api/v1/request/` accepts a public body with no email and then silently skips the send (the form refuses this, `make_request.py:734-748`). It also allows several bodies without `foirequest.create_batch` and skips the 5,000-character body limit for untrusted users (`forms/request.py:34,140-143`). See `docs/INTEGRATION.md` IF-04 / G-10.
- **Upstream lag:** ✅ synced 2026-12-02 (176 commits, upstream `fc36819e2`), deployed. A monthly workflow (`.github/workflows/upstream-lag.yml`) opens an issue if `main` falls more than 40 commits behind (`docs/UPSTREAM_SYNC.md`).

## 5. Other open (non-security) work

- `practice_queue_overdue` Netdata alarm has not been seen to fire in production (`docs/PRACTICE_BODY.md`, `docs/PRODUCTION_DEPLOY.md`).
- Post-gate-flip smoke test (one real request end to end) is not recorded.
- Google Search Console registration.
- Phase 2: "Escalate to mediator" (OIC) has not been verified end to end. Phase 1: logged-out public-thread check.
- Phase 4: the bounce/spam spike never ran, so `emailconnect_adapter/classification.py` still uses assumed header values.
- Accessibility follow-ups: the share modal `<h1>` (`share_buttons.html`), and a modal heading convention.
- Snaglist (`docs/Snaglist.md`): Help page; public bodies without email (data repo); "Propose change" gives a 404.
- Help and knowledge-base content: `content_urls.help`/`throttled` are `/about/` placeholders and the post-upload/attachment help links are hidden until real URLs exist.
- Search alerts: if `searchalert` is ever re-enabled, `search_alert_update_due` must be added to the beat schedule.
- **App search restored (2026-12-23).** Production has no Elasticsearch (`FROIDE_SEARCH_ENABLED = False`). Lists, filters, facets, feeds and public body search read from Postgres. Request text search uses the shared `publicinformation-search` gateway (`app-requests` scope): it returns ranked ids, and Postgres decides what is visible. Requests are indexed on save and fully replaced at 01:30 UTC. Rollout and rollback: `docs/PRODUCTION_DEPLOY.md`. Open:
  - Record available memory on the VPS after a day of use (1,861 MB available right after launch).
  - The gateway writes search terms to its container log, which has no size limit. Turn off its access log and set log rotation.
  - The gateway runbook has no steps for deleting a scope's index.
- **Elasticsearch removal (deferred, separate project; not started).** Decide on document page search first: it still depends on Elasticsearch, is off in production, and needs a privacy review before it could move to the gateway. After that, Elasticsearch can go from the code, dev and CI. Scope and facts: `docs/superpowers/specs/2026-12-15-elasticsearch-removal-note.md` (local, gitignored).
- Websockets are not served under WSGI (moderation live updates).
- Campaign and georegion APIs were kept because the make-request frontend uses them (`similar-request-search.vue`, publicbody choosers).
- Outbound delivery status is tracked. Upstream gets it from Postfix logs (`check_mail_log` -> `email_left_queue` -> `froide/foirequest/signals.py:461`), but prod sends straight to Scaleway TEM and has no Postfix. The fork now polls the TEM Emails API, keyed by the `250 … queued as <uuid>` captured at send time; see `docs/TEM_DELIVERY_STATUS.md`. `DJANGO_TEM_DELIVERY_TRACKING_ENABLED` ships `false` but is `true` in prod since 2026-12-02, after the live delivered and hard-bounce probes passed (`openspec/changes/archive/2026-12-02-track-tem-delivery-status/tasks.md` 5.3–5.4).
- Inbound mail: no open app-side work. The 2026-12-02 recovery and the ownership/troubleshooting rules are in `docs/INBOUND_MAIL.md`. Follow-ups closed: the tuppence `mailgateway` role and tree were removed (`faefd189`), the household-inbox compose declares `mail-delivery`, and the gateway now labels images, alarms on drift and runs a labelled deploy (`1b34664`, `34c6822`, `5bb657f`).
- `hide_public` pre-fill parameter never forces `public=True` on GET: the check at `froide/foirequest/views/make_request.py:112` runs before the hide flags are merged in at line 128 (found 2026-12-11; likely an upstream bug, candidate `fix(upstream):`).
- Contributions backlog for the 10 `fix(upstream):` commits is listed in `docs/UPSTREAM_ALIGNMENT.md` ("Contribution backlog"); none sent upstream yet.
- openspec `2026-08-17-show-full-letter-preview` was archived with 0 of 12 tasks done. It was superseded by `1d9a02c39` (the request body is prefilled with the letter template).

## 6. Note on `docs/superpowers/` before ever tracking it

It contains no live tokens or passwords. It does contain the production
server IP, the maintainer's personal email addresses and domain, a home IP
(in the ngrok hostname and log), and raw inbound-mail captures with
third-party addresses (`spikes/emailconnect-payload/captures/`). Scrub these
before committing any of it.
