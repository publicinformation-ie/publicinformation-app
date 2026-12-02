# TEM delivery status

Production sends FOI mail straight to Scaleway Transactional Email (TEM) over
SMTP and has no Postfix, so the upstream `check_mail_log` → `email_left_queue`
path never fires. Without this feature every outbound `FoiMessage` stays at
`DeliveryStatus.status = "sending"`: request pages never show "sent
successfully" or "delivery has failed", hard bounces create no per-message
status or bounce report, and the requester "your request/message was sent"
confirmation is never sent.

This fork-only feature restores per-message delivery state by polling the TEM
Emails API. See `openspec/changes/track-tem-delivery-status/` for the spec and
design, and `docs/superpowers/spikes/tem-delivery-events/RESULTS.md` (local,
gitignored) for the spike evidence.

## How it works

1. **Capture the provider id at send time.** When TEM accepts a message its SMTP
   `DATA` response is `250 2.0.0 OK: queued as <uuid>`. The UUID equals the TEM
   `Email.message_id`. `froide.foirequest.smtp.EmailBackend` records the final
   `DATA` response and `send_foi_mail()` returns it as
   `FoiMailResult(sent, queue_id)`. `EmailMessageHandler.run_send()` stores the id
   in `froide.tem_status.models.TemDeliveryStatus` when tracking is enabled.
   Only a parsed id counts as a successful handoff.
2. **Poll TEM every five minutes.** `froide.tem_status.tasks.poll_delivery_status`
   lists emails created in the last `TEM_DELIVERY_LOOKBACK_HOURS` (48 by
   default), matches them by `message_id`, and checks tracked non-final messages
   older than that window with a bounded per-id lookup
   (`TEM_DELIVERY_MAX_OLDER_LOOKUPS`, 50 by default).
3. **Record through the existing path.** A changed state is written with
   `froide.foirequest.signals.record_delivery_status()` (shared with the
   `email_left_queue` receiver), so the existing templates, requester
   confirmation, and bounce `ProblemReport` behave as before.

## State mapping

| TEM observation | `DeliveryStatus` |
| --- | --- |
| `new` / `sending`, no soft-bounce flag | leave as `sending` |
| `sending` + `soft_bounce` or `greylisted` | `deferred` |
| `sent` with a recipient-server `250` in `last_tries` | `sent` |
| `sent` without a `250` | leave as `sending` |
| `sent` + `spam` | `sent` (flag noted in the log) |
| `failed` + `hard_bounce`, `mailbox_not_found`, `mailbox_full` | `bounced` |
| `failed` + any other flag (e.g. `blocklisted`, `spam`) | `failed`, no bounce report |
| `canceled` | `failed`, no bounce report |

A `BOUNCE_PUBLICBODY` problem report is created once for a hard bounce. Provider
policy failures (blocklist, spam, cancellation) record `failed` but do not
create a report, because they are not public-body bounces.

**Unverified:** no live soft-bounce sample exists, so the mapping of
`sending` + `soft_bounce`/`greylisted` to `deferred` is from the documented flag
semantics, not observation. A soft bounce that exhausts TEM's retries is treated
as `failed` (no bounce report), which is the conservative choice. Re-check this
row if a real soft bounce appears in the logs.

`DeliveryStatus.log` gets the `last_tries` SMTP code/message plus the provider
status and flags. It never contains credentials or message bodies, and it is
only shown to users who can read the request.

## Credentials

No new secret is needed. The TEM API uses the existing outbound mail
credentials:

- `FOI_EMAIL_HOST_USER` — Scaleway Project ID (the SMTP username)
- `FOI_EMAIL_HOST_PASSWORD` — Scaleway API secret key (the SMTP password)

Requests send `X-Auth-Token: <API secret>` and `project_id=<Project ID>` to
`https://api.scaleway.com/transactional-email/v1alpha1/regions/<region>/emails`.
If either value is missing the task logs a credential error and leaves all
statuses unchanged.

## Enabling

Tracking is **off by default** in code. Production has had it enabled since
2026-12-02 (live delivered and hard-bounce probes passed). Enable it in another
deployment environment with:

```dotenv
DJANGO_TEM_DELIVERY_TRACKING_ENABLED=true
```

Optional settings (defaults shown):

```dotenv
DJANGO_TEM_DELIVERY_API_REGION=fr-par
DJANGO_TEM_DELIVERY_LOOKBACK_HOURS=48
DJANGO_TEM_DELIVERY_MAX_OLDER_LOOKUPS=50
```

The poll cadence is the Celery beat entry `tem-delivery-status`
(`crontab(minute="*/5")`), not a runtime setting. Only enable it where
`FOI_EMAIL_HOST` points at TEM; a sandbox-filtered or locmem backend returns no
queue id, so nothing is tracked.

## Operational notes

- **Requester confirmation mail resumes.** Prod has not sent the "your
  request/message was sent" confirmation since the Postfix path was removed.
  Enabling tracking sends it again for new messages. `confirmation_sent`
  prevents repeats, and there is no backfill: messages sent before enabling are
  not confirmed.
- **No backfill.** Messages sent before tracking was enabled stay at their
  current status.
- **Bounded work.** Each run makes one paginated recent-window request plus at
  most `TEM_DELIVERY_MAX_OLDER_LOOKUPS` per-id lookups.
- **Fails safe.** A provider or API error is logged (without credentials and
  without message bodies) and the statuses are left unchanged; the next interval
  retries. Polling never blocks or delays a send.
- **Final states are not polled.** `sent`, `bounced`, and `failed` stop being
  checked.
- **Rollback.** Set `DJANGO_TEM_DELIVERY_TRACKING_ENABLED=false` (or remove it).
  Sends and existing statuses are unaffected; the model and migration can stay.

## Verification

```bash
pytest froide/tem_status froide/foirequest/tests
ruff check froide/tem_status froide/foirequest/smtp.py \
  froide/foirequest/foi_mail.py froide/foirequest/message_handlers.py
```

Live checks must run in dev/staging with the sandbox gate, not in production: a
hard-bounce probe creates a real problem report and can affect sender
reputation. Send only to your own or a reserved address.

Observed on 2026-12-02 with a local dev instance and one controlled message to an
own address: the SMTP `250 … queued as <uuid>` was captured into
`TemDeliveryStatus`, the initial status was `sending`, and the first poll
(2 seconds after the send) recorded `sent` — 2.3 seconds after the send.

A hard-bounce probe was also run in production the same day, against a private
throwaway request and `test@example.com` (reserved, NULL MX). The first poll
2.3 seconds after the send recorded `bounced`; exactly one
`BOUNCE_PUBLICBODY` report was created with the provider diagnostic, and the
request page rendered "email delivery has failed" plus the technical log. The
probe request, report, and temporary user were deleted afterwards. Tracking
remains disabled for the running service.
