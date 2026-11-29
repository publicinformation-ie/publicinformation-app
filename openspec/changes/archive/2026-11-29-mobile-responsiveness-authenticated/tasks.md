# Tasks

## 1. Mail-safe audit environment

- [x] 1.1 Add a preflight to `scripts/audit-mobile.mjs` for authenticated runs: read `DEBUG`, `FOI_REAL_BODY_SENDING_ENABLED`, `FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS`, `EMAIL_BACKEND`, `EMAIL_HOST` and `EMAIL_FILE_PATH` through `manage.py shell`, print them, and exit non-zero if real FOI sending is enabled or general mail is not a local backend
- [x] 1.2 Record the authenticated-run environment contract (sandbox gate off, empty allowlist, filebased mail to a temp dir, empty `EMAIL_HOST`) in `docs/MOBILE_RESPONSIVENESS_AUDIT.md` as the copy-pasteable server command
- [x] 1.3 Add a post-run outbound-mail check to the audit script: fail when the mail output directory or server log shows delivery to an address outside the local backend, and report the check in the run summary
- [x] 1.4 Confirm the sandbox gate drops an external recipient in this configuration by running the existing `froide/foirequest/tests/test_smtp.py` suite and, once, a live drop with the audit server running

## 2. Logged-in audit data

- [x] 2.1 Add `scripts/seed-audit-user.py` creating a non-staff `audit@example.com` user with a practice-authority request holding a two-message thread, a completed public request, a draft, and a followed request; refuse to run unless `DEBUG` is true and `FOI_REAL_BODY_SENDING_ENABLED` is false
- [x] 2.2 Ensure the practice authority exists before seeding (this dev database has none): the script runs `manage.py seed_practice_body` itself when the body is missing, rather than assuming it
- [x] 2.3 Make the seeder idempotent and namespaced: a second run replaces its own objects and touches nothing else in the dev database
- [x] 2.4 Run the seeder and confirm each logged-in route renders with content (`/account/`, `/account/requests/`, `/account/drafts/`, `/account/following/`, `/account/settings/`, profile, `/request/<slug>/`, `/make-request/`)

## 3. Authenticated audit mode

- [x] 3.1 Add opt-in authenticated mode to `scripts/audit-mobile.mjs`: log in over HTTP with a cookie jar from env-var credentials, take the `sessionid` cookie, and pass it to Lighthouse via `--extra-headers`; leave the default run untouched
- [x] 3.2 Fail the run early and name what is missing when authenticated mode is requested without usable credentials
- [x] 3.3 Add the logged-in route list for authenticated runs: dashboard, my requests, drafts, following, projects, subscriptions, settings, profile, an owned request detail, a draft edit page, and the make-request wizard
- [x] 3.4 Treat a report whose final URL is the login page as a failed page rather than a passing one
- [x] 3.5 Run the authenticated audit against the production build and record the baseline (`target-size`, `unsized-images`, `label-content-name-mismatch`, `cumulative-layout-shift`, `meta-viewport`, accessibility and performance) for every logged-in route

## 4. Remediate what the baseline shows

- [x] 4.1 Fix touch-target and spacing failures on logged-in pages in the shared stylesheet or the component partial that owns each element, not in per-page overrides
- [x] 4.2 Fix `unsized-images` failures on logged-in pages, including the make-request wizard components carried over from the previous change, adding intrinsic dimensions without changing the existing sizing classes
- [x] 4.3 Fix `label-content-name-mismatch` and other accessibility failures on logged-in pages without changing visible copy
- [x] 4.4 Fix any logged-in page above the CLS threshold that still shifts in the production build
- [x] 4.5 Drive the logged-in actions by hand at 320, 360 and 412 px and fix horizontal overflow: follow and unfollow, save settings and profile, comment, edit a draft, and submit one request to the practice authority
- [x] 4.6 Re-run the authenticated audit and confirm every logged-in route meets the thresholds in `specs/ui/mobile-responsiveness`

## 5. Regression coverage

- [x] 5.1 Add logged-in axe cases to `froide/tests/live/test_accessibility.py` using the existing `do_login` helper, covering dashboard, my requests, drafts, following, settings, profile and an owned request detail
- [x] 5.2 Run `pytest froide/tests/live` and confirm the new cases pass and no existing case regresses

## 6. Verification and documentation

- [x] 6.1 Re-run the unauthenticated audit and confirm the public routes still meet their thresholds, so the logged-in work did not regress them
- [x] 6.2 Run `pnpm build`, `ruff check froide` and `npx eslint scripts` and confirm no new failures; report any pre-existing failures separately
- [x] 6.3 Update `docs/MOBILE_RESPONSIVENESS_AUDIT.md` with the authenticated recipe, the mail-safety setup and the results table, and list any findings deliberately left open with the reason
- [x] 6.4 Confirm after every audit run that no mail left the machine: the mail output directory holds only local notifications and the server log shows the sandbox gate dropping external recipients

## Workflow follow-up

- Once implementation is complete and verified, run `openspec archive mobile-responsiveness-authenticated` to finalize the change.
