# Proposal

## Why

Production sends FOI mail straight to Scaleway Transactional Email (TEM) and has
no Postfix, so nothing ever emits `email_left_queue` and every outbound
`FoiMessage` stays at `DeliveryStatus.status = "sending"` forever. Request pages
therefore never show "sent successfully" or "delivery has failed", TEM hard
bounces produce no per-message status or bounce problem report, and the requester
"your request/message was sent" confirmation is never sent at all. The spike
(local note, not committed: `docs/superpowers/spikes/tem-delivery-events/RESULTS.md`)
showed the TEM API already exposes per-recipient delivery/bounce state, and that
the SMTP `250` response contains the TEM queue id (equal to the API's
`Email.message_id`), so status can be restored without Postfix or a webhook.

## What Changes

- Capture the TEM queue id (`250 … queued as <uuid>`) from the SMTP `DATA`
  response when an FOI message is sent, and store it against that
  `FoiMessage` in a new fork-only model.
- Add a periodic Celery task that polls the TEM Emails API for recent messages
  (plus a bounded lookup of older non-final messages), maps TEM
  status/flags/last-try information to `DeliveryStatus` values, and records them
  through the existing delivery-status path so the current UI and bounce
  `ProblemReport` behaviour are reused. This also resumes the requester
  sent-confirmation mail for new messages; no backfill is performed.
- Add a setting to enable/disable tracking; default disabled in tests/dev unless
  explicitly configured.
- Leave inbound bounce-mail handling unchanged: the upstream `froide/bounce`
  path stays disabled (no IMAP bounce mailbox, no VERP `Return-Path` on FOI
  mail). TEM API state is the source of per-message bounce status.
- Document the mapping and the operational fallback (the `queued as` wording is
  not a documented contract) and cover the flow with tests.

No TEM webhook, SNS topic, or public endpoint is introduced. Existing
`FoiMessage` and `DeliveryStatus` semantics stay unchanged; the default
`email_left_queue` behaviour stays unchanged (the poller may suppress the bounce
report for non-bounce provider failures); `delivered` maps onto the existing
`sent` status.

## Capabilities

### New Capabilities

- `foi/delivery-status`: Defines how outbound FOI messages obtain per-message
  delivery state from the transactional email provider, how provider ids are
  correlated to `FoiMessage`, and how provider states map to the user-visible
  sent / pending / failed statuses.

### Modified Capabilities

- None.

## Impact

- `froide/tem_status/` (new fork-only app): model + migration, TEM API client,
  status mapping, Celery task, admin hook if useful.
- `froide/foirequest/smtp.py` and `froide/foirequest/foi_mail.py`: small,
  upstream-friendly change to expose the SMTP queue id; `message_handlers.py`
  records it when one was captured (presence of the id is the success signal).
- `froide/settings.py`: new settings and a beat entry.
- `froide/bounce/` and `BOUNCE_EMAIL_*`: deliberately unchanged; inbound DSN
  handling is not enabled or extended.
- `infra/ansible/roles/froide/templates/env.j2`: no new secret; the TEM API uses
  the existing `FOI_EMAIL_HOST_USER` (Project ID) and
  `FOI_EMAIL_HOST_PASSWORD` (API secret key). Optional env flags only.
- Tests under `froide/tem_status/tests/` and the send-path test.
- No public API change, no breaking change, no core-model migration.
