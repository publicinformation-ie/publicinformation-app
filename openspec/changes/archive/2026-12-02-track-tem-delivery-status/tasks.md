# Tasks

## 1. Fork-only app and storage

- [x] 1.1 Create `froide/tem_status/` (`apps.py`, `models.py`, `__init__.py`), register it in `INSTALLED_APPS`, and add the `TemDeliveryStatus` model with a `OneToOneField` to `FoiMessage`, a unique indexed `provider_message_id`, raw `provider_status`/`provider_flags`, and `last_checked_at`/`created`; verify the app loads with `python manage.py check`.
- [x] 1.2 Create and run the `tem_status` migration; verify `python manage.py makemigrations --check --dry-run` reports no missing migrations.
- [x] 1.3 Add the safe-default settings (`TEM_DELIVERY_TRACKING_ENABLED=False`, `TEM_DELIVERY_API_REGION`, `TEM_DELIVERY_LOOKBACK_HOURS`, `TEM_DELIVERY_MAX_OLDER_LOOKUPS`) and the beat entry; verify a settings test asserts the default is off and the beat task name is registered.
- [x] 1.4 Register the model in the Django admin as a read-only diagnostic view (or an inline on `FoiMessage`); verify the admin changelist loads in a test client request.

## 2. Send-path capture

- [x] 2.1 Extend `froide/foirequest/smtp.py` so the backend records the final SMTP `DATA` `(code, response)` after `sendmail()`, without changing recipient filtering, `SMTPRecipientsRefused` handling, or failure behaviour; verify with a unit test using a fake SMTP connection.
- [x] 2.2 Parse `queued as <uuid>` from the recorded response in a small helper, returning `None` for unrelated, multiline, or malformed responses; verify tests cover a normal TEM `250`, a non-TEM `250`, and an empty response.
- [x] 2.3 Change `send_foi_mail()` to return the sent count plus the optional queue id, and update `EmailMessageHandler.run_send()` to create the `TemDeliveryStatus` row when tracking is enabled **and a queue id was parsed** (the id is the only success signal); verify a send-path test stores the id, an unparseable response still marks the message sent, and a backend failure records no id.
- [x] 2.4 Add a test that tracking disabled performs no extra queries/writes and leaves the existing `DeliveryStatus="sending"` behaviour untouched; include the sandbox-filter case where the backend returns `True` without an SMTP exchange and the locmem test backend case where no `250` exists.

## 3. TEM API client and state mapping

- [x] 3.1 Implement a small TEM client (`GET /emails` recent window plus bounded `?message_id=` lookup, paginated, with `X-Auth-Token`, `project_id`, `since`, `page_size`) using the existing `FOI_EMAIL_HOST_USER`/`FOI_EMAIL_HOST_PASSWORD`, with timeouts and a clear error type; verify with mocked HTTP tests for success, 401, 429/5xx, pagination, and the per-id lookup.
- [x] 3.2 Implement the provider-state → `DeliveryStatus` mapping: `sent` only with a recipient-server `250`, `deferred` for soft-bounce/greylisted retries, `bounced` for hard/mailbox-not-found failures, `failed` for other failed/cancelled rows; `sent` with a spam flag stays `sent`; verify table-driven tests cover each row.
- [x] 3.3 Add a test proving a `sent` record without a `250` last try stays pending, a missing `last_tries` entry does not crash, and a `failed`+blocklist/cancel row maps to `failed`.
- [x] 3.4 Verify the soft-bounce mapping against TEM docs/tests; if the documented fields differ, update the mapping and its table-driven test in the same change (design open question).

## 4. Polling task and status recording

- [x] 4.1 Add the Celery task that finds tracked, non-final messages, fetches the recent TEM window, matches `message_id`, runs the bounded older per-id sweep, and updates `TemDeliveryStatus`; verify a task test with mocked API and two tracked messages updates only the matching one and checks an older non-final message by id.
- [x] 4.2 Record the mapped status only when it changes, through a helper extracted from `save_delivery_status` (signal keeps its current behaviour); pass `report_bounce=False` for non-bounce `failed`; verify a task test records one update per transition, none on a repeat poll, and no `BOUNCE_PUBLICBODY` for a blocklist/cancel row.
- [x] 4.3 Verify side effects through the existing receiver: one delivered transition sends at most one requester confirmation, and one hard bounce creates exactly one `BOUNCE_PUBLICBODY` problem report across repeated polls.
- [x] 4.4 Verify final statuses stop being polled/updated, that a provider API failure leaves statuses unchanged and is logged without credentials, and that overlapping task runs cannot create two bounce reports (transaction + `select_for_update` test).
- [x] 4.5 Verify the beat entry runs the task on the configured interval and is a no-op when tracking is disabled.

## 5. Configuration, docs, and live verification

- [x] 5.1 Document the feature and the state mapping in `docs/` (new `docs/TEM_DELIVERY_STATUS.md` or a section in `docs/PRODUCTION_DEPLOY.md`), including the credential reuse, the resumed requester confirmation, and the rollback flag; verify the documented commands/behaviour match the code.
- [x] 5.2 Update the deploy template (`infra/ansible/roles/froide/templates/env.j2`) with the optional enable flag only (`DJANGO_TEM_DELIVERY_TRACKING_ENABLED`; no new secret); verify the rendered template contains the flag and no secret.
- [x] 5.3 In dev/staging with the sandbox gate, send one controlled message to an own address and confirm the request page moves `sending` → `sent` after a poll; record the observed timings. (Local dev + TEM, 2026-12-02: queue id captured, `sending` → `sent` on the first poll, 2.3 s after send; recorded in `docs/TEM_DELIVERY_STATUS.md`.)
- [x] 5.4 In dev/staging, send one controlled hard-bounce probe to a reserved domain and confirm the page shows "delivery has failed", the technical log contains the provider diagnostic, and exactly one problem report exists; remove the test message/report afterwards. (Production probe, 2026-12-02, private throwaway request to `test@example.com`: `bounced` on the first poll 2.3 s after send, exactly one report, page rendered the failure + log; probe data deleted. Tracking left disabled.)
- [x] 5.5 Send one controlled soft-bounce probe if a safe target is available; otherwise record the remaining uncertainty and keep the conservative mapping. (No safe soft-bounce target; uncertainty recorded in `docs/TEM_DELIVERY_STATUS.md`.)

## 6. Integration checks

- [x] 6.1 Run `pytest froide/tem_status froide/foirequest/tests` and confirm all new and existing tests pass. (293 passed, 2 skipped; the only failure, `test_redaction_urls`, also fails at HEAD and is unrelated to this change.)
- [x] 6.2 Run `ruff check` and `ruff format --check` and confirm no lint regressions.
- [x] 6.3 Review `git diff` for credential leakage (no tokens, no full recipient addresses in logs/tests) and confirm the fork-only boundary aside from the documented send-path change.
- [x] 6.4 Confirm the change does not enable `bounce_enabled`, does not add `BOUNCE_EMAIL_*` settings, and leaves `froide/bounce/` untouched (`git diff --stat`); document that inbound DSN handling remains disabled and is not a delivery-status source.

## Workflow follow-up

- Archive the change with `openspec archive track-tem-delivery-status` after implementation, deploy, and the project's review requirements are satisfied.
