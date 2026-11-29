# Proposal

## Why

The previous change (`mobile-responsiveness-audit`, archived 2026-11-29) took every **login-free** public page to Lighthouse `target-size` = 1, `unsized-images` = 1, no label-name failures and CLS 0. It deliberately stopped at the login wall, so half the product — the half where the real actions live (making a request, managing drafts, settings, following, commenting) — has never been measured on a mobile device. Two findings were carried forward because no data or scope existed: `/make-request/` still fails `unsized-images` (0.5), and `/request/<slug>/` has never been audited because the dev database has no requests.

That leaves the original goal only half met: "all functions visible and usable on a mobile device". This change closes it for authenticated users, and does so without a single byte of mail leaving the machine.

## What Changes

- **Authenticated audit mode.** `scripts/audit-mobile.mjs` gains an opt-in authenticated run: it logs in over HTTP with a cookie jar and passes the session cookie to Lighthouse, so the same report pipeline covers logged-in routes. Unauthenticated behaviour is unchanged.
- **Reproducible logged-in data.** A dev-only seeder creates (or resets) a dedicated non-staff audit user with realistic content: a sent request with a message thread, a completed public request, a draft, and a followed request. It refuses to run unless the environment looks like local development.
- **Mail-safe audit contract.** An explicit environment for every authenticated run: outbound FOI mail gated off with an empty recipient allowlist, general Django mail to a file-based backend in a temp directory, no SMTP host. Each run is followed by a check that nothing was delivered externally, and the wizard submission targets the seeded fake "Practice Authority" rather than a real Irish public body.
- **Remediate what the audit finds** across the account area, request detail, and the make-request wizard — templates, Vue components, and the shared stylesheet — closing the `/make-request/` `unsized-images` carry-over in the process.
- **Regression net.** Logged-in axe checks are added to the existing Playwright suite (`froide/tests/live/test_accessibility.py`), so the logged-in surface cannot silently regress once audited.
- **Docs.** `docs/MOBILE_RESPONSIVENESS_AUDIT.md` gains the authenticated recipe, the mail-safety setup, and a results table for logged-in routes.

## Capabilities

### New Capabilities
- `tooling/mobile-audit`: the mobile audit harness itself — running it against authenticated routes, and the guarantee that an audit run cannot deliver mail to an external recipient.

### Modified Capabilities
- `ui/mobile-responsiveness`: the existing five requirements are scoped to "login-free public pages". Logged-in pages must meet the same thresholds, so the requirements widen and each gains a logged-in scenario.

## Impact

- `scripts/audit-mobile.mjs`, plus a new dev-only seeding script under `scripts/`.
- `frontend/styles/` (shared touch-target and component styles), account and foirequest templates, and the make-request Vue components.
- `froide/tests/live/test_accessibility.py` and its `utils.py` login helper.
- `docs/MOBILE_RESPONSIVENESS_AUDIT.md`, `openspec/specs/ui/mobile-responsiveness/`, `openspec/specs/tooling/mobile-audit/`.
- No production behaviour change beyond the templates and styles that are fixed; no new runtime dependency. No mail is sent: locally `FOI_REAL_BODY_SENDING_ENABLED` is false with an empty allowlist (every FOI recipient is dropped by `froide/foirequest/smtp.py`), and general Django mail defaults to the console backend.
