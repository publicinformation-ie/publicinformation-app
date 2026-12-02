# Design

## Context

See `proposal.md` — Why, and `specs/foi/delivery-status/spec.md` for the required
behaviour. Current constraints that shape the approach:

- Outbound FOI mail goes through `EmailMessageHandler.run_send()` →
  `send_foi_mail()` → `froide.foirequest.smtp.EmailBackend`, which calls
  `smtplib.SMTP.sendmail()`. The final `DATA` response is currently discarded.
- `run_send()` creates a `DeliveryStatus` row with status `sending` after every
  send attempt (even when the backend returns `False`). `save_delivery_status()`
  in `froide/foirequest/signals.py` is the only code that advances it.
- Prod has no Postfix and strips `check_mail_log`/`fetch-mail` from the beat
  schedule, so the signal is never emitted there. As a result the requester
  "your request/message was sent" confirmation is currently never sent in prod.
- TEM exposes delivery state through `GET /emails` (`status`, `status_details`,
  `flags`, `last_tries[]`) and also supports SNS-backed webhooks.
- The existing SMTP credentials are also TEM API credentials: the SMTP username
  is the Project ID and the SMTP password is the API secret key. No new secret
  is needed.
- **Evidence base** (the full note is local-only and gitignored, so the
  load-bearing facts are repeated here):
  - A live SMTP send returned `250 2.0.0 OK: queued as 9a6ae492-…`; a
    `GET /emails?message_id=9a6ae492-…` returned that message with
    `status: "sent"`, `status_details: "success"`, and a recipient-server `250`
    in `last_tries`.
  - A probe to the reserved `test@example.com` was accepted at `RCPT` (`250`),
    then the API showed `status: "failed"`, `status_details: "dropped"`,
    `flags: ["mailbox_not_found"]`, and `last_tries[0].code = -1` with
    "recipient doesn't accept emails (NULL MX)" about 0.6 s later.
  - API auth with the existing SMTP credentials (`X-Auth-Token` = SMTP password,
    `project_id` = SMTP username) returned `200`.
  - The live account had no webhooks configured; the recent email list was
    uniformly `sent`, confirming polling is the only already-available signal.
- **Inbound bounce mail is not a viable source here.** `FROIDE_CONFIG["bounce_enabled"]`
  is `False`, no `BOUNCE_EMAIL_*` mailbox is configured, and FOI mail has no VERP
  `Return-Path`. A DSN that reaches a request's secret address is tagged and
  creates a `ProblemReport` but does not set `DeliveryStatus`; a DSN to a
  `bounce+token@` address becomes a `DeferredMessage`. Enabling that path would be
  a separate infrastructure change and is not needed for per-message status.
- **Webhook delivery is SNS-only.** TEM webhooks publish to a Scaleway Topics and
  Events topic, which then POSTs an SNS envelope to an HTTP(S) subscription
  (`SignatureVersion: 1`, certificate at `SigningCertURL`). The subscription must
  be confirmed manually; there is one webhook per domain and a beta quota. Event
  retry cadence is undocumented, and `email_headers` content was not verified
  because no webhook resource was created.
- **Observed latency:** a hard-bounce probe was `failed`/`dropped` about 0.6 s
  after send; the delivered probe was `sent` with a recipient-server `250` within
  seconds. A 5-minute poll is comfortably adequate.

## Goals / Non-Goals

**Goals:**

- Restore `sent` / `deferred` / `bounced` / `failed` (and the existing
  `sending`) states for new outbound FOI messages, with the existing UI and side
  effects.
- Keep the work fork-only except for a small, upstream-friendly send-path change.
- Fail safe: tracking problems never block or roll back a send.

**Non-Goals:**

- Near-real-time status, webhook/SNS infrastructure, or a new public endpoint.
- A new user-visible "delivered" label; `sent` continues to mean delivered.
- Backfilling statuses for messages sent before deployment.
- Changing bounce-address (VERP) handling, enabling upstream `bounce_enabled`,
  or wiring an inbound bounce mailbox.

## Decisions

### 1. Poll the TEM Emails API instead of using webhooks

Chosen because it needs no new public surface, no SNS topic/subscription, no
subscription confirmation, no SNS certificate verification, and no beta-quota
resource. It also reuses credentials already on the app server. The API exposes
everything the UI needs: hard bounce, soft bounce/retry, and accepted-by-recipient.

Alternatives considered:

- **TEM webhook → SNS → HTTPS endpoint.** Gives explicit `email_delivered` /
  `email_dropped` events, but adds an endpoint, SNS signature verification, a
  manual confirmation step, and a per-domain webhook resource. Better if
  near-real-time is later required.
- **TEM webhook → SNS with no HTTP subscription, poll
  `/webhooks/{id}/events`.** Avoids the endpoint but still creates SNS + webhook
  resources and depends on `data`/`email_headers` contents that were not verified.
- **Local Postfix relay.** Adds infrastructure and defeats the direct-to-TEM
  design; rejected.

### 2. Correlate by the provider queue id captured at send time

The SMTP `DATA` response is parsed for `queued as <uuid>`; that UUID is stored as
the provider message id. This is deterministic and was verified against the live
API. If parsing fails, the message simply stays `sending` and an operator-visible
warning is logged.

Alternatives considered:

- **RFC `Message-ID` from webhook `email_headers`.** Not available through the
  Emails API, and the header payload was not verified.
- **Recipient + subject + time window.** Fragile and ambiguous for repeat
  messages to the same body.

### 3. Store provider state in a new fork-only app/model

New `froide/tem_status/` app with a model like:

```
TemDeliveryStatus
  message            OneToOne(FoiMessage, related_name="tem_delivery")
  provider_message_id CharField(36, unique=True, db_index=True)
  provider_status    CharField      # raw TEM status
  provider_flags     JSONField      # raw flags list
  last_checked_at    DateTimeField
  created            DateTimeField
```

Keeping it out of `foirequest` avoids a core migration and upstream merge
conflicts. `DeliveryStatus` remains the single source of truth for the UI.

Alternative considered: add `provider_message_id` to `DeliveryStatus`. Fewer
moving parts, but it is a core-model migration in an upstream app; the fork-only
model is cleaner and also holds raw provider state for diagnostics.

### 4. Capture the SMTP response in the existing backend

Add a small `smtplib.SMTP` subclass (or a `data()` wrapper installed on the
connection) that stores the final `(code, response)` on the backend. Django's
`open()`/`close()` own the connection lifecycle; `_send()` installs the wrapper
and reads `last_data_response` after `sendmail()` without changing error
handling.

`send_foi_mail()` returns a small result (`sent` count + optional queue id)
instead of a bare int; existing callers that ignore the return value are
unaffected. `run_send()` records the queue id when one was parsed — the presence
of the id is the only success signal, because `run_send()` sets `message.sent`
unconditionally and the sandbox filter can return `True` without any SMTP
exchange. Record it after the existing `message.save()` so `email_message_id` is
persisted before the first poll. A send that fails or yields no id records
nothing and keeps the existing behaviour.

Alternative considered: query TEM by recipient/time immediately after send to
recover the id. Rejected as racy and ambiguous.

### 5. Poll a recent window plus a bounded older sweep, emit only on change

A Celery beat task runs every ~5 minutes. It lists TEM emails created in the last
24–48 hours (`GET /emails?project_id=…&since=…&page_size=100`, paginated),
matches `message_id` against tracked provider ids, and updates rows that are not
final. A bounded per-id lookup (`?message_id=<uuid>`) covers tracked non-final
messages older than the window, so a long-deferred message cannot age out and
stay pending forever.

Mapping (driven by the `Email` row, not the webhook event names):

| TEM observation | Delivery status |
| --- | --- |
| `Email.status` `new` / `sending`, no failure flag | `sending` (leave as is) |
| `Email.status` `sent`, `status_details` `success`, last try code `250` | `sent` |
| `sending` + `soft_bounce` or `greylisted` flag | `deferred` |
| `failed` + `hard_bounce` / `mailbox_not_found` / `mailbox_full` | `bounced` |
| `failed` + any other flag, or `canceled` | `failed` |
| `sent` + `spam` flag | `sent` (record the flag in the log) |

Only when the mapped status differs from the last stored status does the task
update through the existing path with the message's `email_message_id`, the
mapped status, and the `last_tries` diagnostics joined into `log`. This reuses
the template UI and the guarded requester confirmation.

`save_delivery_status()` creates a `BOUNCE_PUBLICBODY` report for **any**
`is_failed()` status, and `can_resend_bounce` is true for all of them. To avoid
mislabeling a blocklist/spam/cancel as a public-body bounce, extract the
recording body into a helper with a `report_bounce` flag (default true). The
signal keeps its current behaviour; the poller passes `report_bounce=False` for
the `failed` row and `True` for `bounced`. The `failed` UI and the resend
affordance remain as they are for other failed statuses.

Alternative considered: call `DeliveryStatus` directly from the task. It would
duplicate the confirmation logic and bypass the `email_message_id` lookup;
sharing the helper keeps one code path.

### 6. Settings and credentials

Add fork settings (defaults safe):

- `TEM_DELIVERY_TRACKING_ENABLED = False`
- `TEM_DELIVERY_API_REGION = "fr-par"`
- `TEM_DELIVERY_LOOKBACK_HOURS = 48`
- `TEM_DELIVERY_MAX_OLDER_LOOKUPS = 50` (bounds the per-id sweep)

Reuse `FOI_EMAIL_HOST_USER` / `FOI_EMAIL_HOST_PASSWORD` for API auth. Enable only
in `Production` (or via env), and only when the mail host is TEM. Tests never
call the live API; they mock it. The poll cadence is the beat entry (~5 min), not
a runtime setting; changing it means editing the schedule. Boolean settings need
the `DJANGO_` env prefix in this project (e.g.
`DJANGO_TEM_DELIVERY_TRACKING_ENABLED`).

### 7. Testing

- Unit tests for parsing the queue id from representative `250` responses and
  for ignoring unrelated/multiline responses.
- Unit tests for the TEM-state → `DeliveryStatus` mapping, including 250-only
  delivery, hard bounce, soft bounce, provider-policy `failed`, spam-with-`sent`,
  and final-state no-ops.
- Task tests with a mocked API: idempotent confirmation, exactly one problem
  report across repeated polls, the older non-final per-id sweep, and no report
  for a blocklist/cancel `failed`.
- A send-path test that a successful send stores the provider id; a send without
  a parseable id and a backend returning `False` still behave as today.
- A concurrency test that two overlapping task runs cannot create two bounce
  reports for the same message.
- Optional dev-only live check against TEM with sandbox/own addresses.

### 8. Inbound bounce-mail handling is left unchanged

Inbound bounces are **not** part of this change. The upstream `froide/bounce`
path is disabled in this deployment (`bounce_enabled=False`, no IMAP mailbox,
no VERP `Return-Path` on FOI mail), and its DSN handling would not set
`DeliveryStatus` anyway. The TEM Emails API already reports per-message hard and
soft bounces, which is the state the request page needs.

Leaving it alone also avoids two sources of truth: if the IMAP bounce path were
enabled later, a DSN could describe the same bounce as the API poll. The two
paths would then need an explicit precedence rule (and the inbound path would
need to set `DeliveryStatus` at all); that is a separate change.

Alternative considered: enable `bounce_enabled`, configure a bounce mailbox, and
parse DSNs instead of polling. Rejected because FOI mail has no VERP envelope
sender, the mailbox infrastructure does not exist, and DSNs are less structured
than the API's `status`/`flags`/`last_tries`.

## Risks / Trade-offs

- **`queued as <uuid>` is not a documented contract** → parse defensively, log a
  warning and leave the message `sending` if it is absent; add the webhook path
  later if TEM changes the response.
- **`Email.status: sent` may mean handoff rather than inbox delivery** → require
  a `250` in `last_tries` before mapping to `sent`; otherwise keep `sending`.
- **Soft-bounce shape was not observed live** → verify the `sending` +
  `soft_bounce`/`greylisted` mapping with one controlled soft-bounce send before
  enabling in prod.
- **Enabling tracking resumes requester confirmation mail** that prod has not
  sent since the Postfix path was removed → `confirmation_sent` prevents repeats;
  no backfill, so only messages sent after enable get a confirmation. Call this
  out in the deploy note.
- **Polling cost/rate limits** → one paginated recent-window request plus a
  bounded per-id sweep per interval; no unbounded per-message polling.
- **A message can stay non-final past the lookback window** (TEM retry cadence is
  undocumented) → the bounded older sweep keeps checking it, and an alert fires
  if it stays non-final for too long.
- **Overlapping beat runs could double-create a bounce report** →
  `transaction.atomic()` + `select_for_update()` on the message and the existing
  existence check; add a concurrency test.
- **Hard-bounce probes must not run against prod**: a real bounce creates a real
  `BOUNCE_PUBLICBODY` report and can affect sender reputation → run the live
  probes in dev/staging against reserved domains, and clean up any report/test
  message afterwards.
- **No retroactive statuses** → messages sent before deploy stay `sending`; a
  backfill by date is possible later but is not part of this change.
- **Diagnostic text may contain recipient information** → it goes only into
  `DeliveryStatus.log`, which is already gated to users who can read the request;
  credentials and message bodies are never logged.
- **Existing config oddity:** `FOI_MAIL_SERVER_HOST` is unset in prod, so
  Message-IDs end in `mail.example.com`. It does not affect this design, but it
  should be fixed separately.

## Migration Plan

1. Ship the new app, model, settings (disabled), and beat entry.
2. Deploy and run the migration; verify the beat task runs and no-ops while
   disabled.
3. Enable `TEM_DELIVERY_TRACKING_ENABLED` in a dev/staging deployment, send a
   controlled test to an own address, and confirm the request page moves
   `sending` → `sent`.
4. Send one controlled hard-bounce probe (reserved domain) in that deployment and
   confirm `bounced` plus exactly one problem report; remove the test message and
   report afterwards. Do not run bounce probes against production.
5. Enable tracking in production and watch the first few real messages.
6. Rollback: disable the setting; messages keep their current status and sends
   are unaffected. The model and migration can stay in place.

## Open Questions

- Exact TEM state for a soft bounce after retries exhausted: `failed` with
  `soft_bounce`, or `failed` with a different flag. Resolve during implementation
  with one controlled send; it only changes one row of the mapping table.
