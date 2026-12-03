# Inbound mail to Froide

Status: current as of 2026-12-02. Outbound delivery status is a separate
subject; see `docs/TEM_DELIVERY_STATUS.md`.

## The path

```
sender MTA
  -> MX 10 mail.emailaddress.ie (46.62.250.157)
  -> mailgateway Postfix: postscreen, then smtpd -> relay:2525
  -> relay: rspamd, pick route by recipient domain
  -> POST https://foi.publicinformation.ie/api/emailconnect-webhook/
  -> Froide: verify HMAC, process_mail, attach to FoiRequest or defer
```

The gateway is a separate repository (`mailgateway`, GitHub
`gingertechie/email2http`) deployed at `/opt/mailgateway` on the mail VPS.
`in.publicinformation.ie` has a single MX, so there is no provider fallback:
if the gateway rejects or defers, the sender queues and retries.

Froide authenticates the webhook with `X-Webhook-Signature`, an HMAC-SHA256 of
the raw body using `EMAILCONNECT_WEBHOOK_SIGNING_SECRET`. The secret must match
`vault_webhook_secret_publicinformation` in the gateway vault. The URL carries
no token.

## Request addresses

Froide gives each request a secret address:

```
<username with _ replaced by .>.<10 random chars>@in.publicinformation.ie
```

The value is stored in `FoiRequest.secret_address` and is what the request page
and notification mail use. Example:

```
dave.anderson.ie.d366b6a2cy@in.publicinformation.ie
```

The bare account name (`dark_crawler_16@…`) is **not** a request address. Mail
to it reaches Froide but cannot be matched to a request, so it is stored in the
deferred queue with `request = NULL`.

The gateway's `recipient_pattern` for this domain is observe-only: an unexpected
local part is logged as `rcpt_shape: unexpected` and still delivered.

## Why a message may not appear on the request page

Check these in order.

1. **Wrong recipient address.** No matching `FoiRequest.secret_address`.
   Result: `DeferredMessage` with `request = NULL`.
2. **Correct address, unknown sender.** Froide finds the request, then tries to
   match the sender to a public-body email. If there is no match and the mail
   is not a bounce, it defers the message. Result: `DeferredMessage` with the
   request set and `delivered = False`. This is normal moderation, not a
   delivery failure. Replies from a personal address (for example a test from
   `proton.me`) always land here. A real reply from the public body's domain
   goes straight through.
3. **Spam classification.** Result: `DeferredMessage` with `spam = True`.
4. **Gateway rejected or deferred the mail.** Nothing is stored. The sender
   sees the SMTP error (for example `450` first contact, `550` DNSBL, `554`
   relay access denied) and retries or bounces. Check the gateway logs.

The public request page never shows deferred mail. It becomes visible only
after an admin delivers it.

### Deferred queue

Admin:

```
/admin/foirequest/deferredmessage/
```

Useful actions:

- **Deliver and mark as no spam** — delivers to the request already recorded on
  the deferred row.
- **Redeliver to…** — choose a request explicitly. The action replaces the
  original recipient with that request's `secret_address` first, so it can
  rescue mail sent to a wrong address.
- **Mark as spam** — deletes duplicates and remembers the sender.

When a message is delivered manually and no sender public body matches, Froide
falls back to the request's public body. A personal test message will therefore
look like a reply from that body. Delete the test message afterwards if the
request is real.

## Troubleshooting

### Gateway

On `46.62.250.157`:

```bash
C="docker compose -f /opt/mailgateway/docker-compose.yml"
$C ps                                  # postfix, relay, rspamd, unbound healthy
$C logs --since 1h postfix | grep -i '<sender-or-recipient>'
$C logs --since 1h relay   | grep -i '<sender-or-recipient>'
$C exec -T postfix postqueue -p        # should be "Mail queue is empty"
$C exec -T relay wget -qO- http://127.0.0.1:8080/status
```

Expected relay line for a delivered message:

```json
{"decision":"accept","route":"in.publicinformation.ie","delivery_status":200,"error":null}
```

Config sanity checks:

```bash
$C exec -T postfix postconf relay_domains
$C exec -T postfix cat /var/lib/postfix/relay_domains
$C exec -T postfix postconf postscreen_pipelining_enable postscreen_non_smtp_command_enable
$C exec -T postfix ls -l /etc/postfix/routes.json
```

`relay_domains` must list both routes. The postscreen after-greeting tests must
be `no`; if either is `yes`, every new client IP gets `450 4.3.2` on first
contact. `routes.json` must exist in the container.

Health-check alarms (mailgateway `feat/image-ctx-label`, pending deploy). The
10-minute check sends `/fail` with one of these bodies:

- `foreign build: <container>: <got|none> != <expected>`: a running container
  was not built from the deployed tree (`none` means an unlabelled image).
  Redeploy from the mailgateway repo.
- `relay_domains missing <domain>`: a `routes.json` domain is absent from
  Postfix `relay_domains`. Check with the config commands above.

### Froide

On the app host:

```bash
cd /mnt/data/froide/app
set -a; . ./.env; set +a
/usr/local/bin/uv run python manage.py shell
```

```python
from datetime import datetime, timedelta, timezone
from froide.foirequest.models import FoiMessage, DeferredMessage

since = datetime.now(timezone.utc) - timedelta(hours=3)
FoiMessage.objects.filter(timestamp__gte=since).values_list(
    "timestamp", "request_id", "is_response", "sender_email", "recipient_email"
)
DeferredMessage.objects.filter(timestamp__gte=since).values_list(
    "timestamp", "recipient", "sender", "request_id", "delivered", "spam"
)
```

Also check the worker log for `process_mail` errors:

```bash
journalctl -u froide-celery-worker --since '1 hour ago' | grep -iE 'process_mail|Traceback|ERROR'
```

## 2026-12-02 inbound outage

### Symptom

Mail to `in.publicinformation.ie` did not arrive. The first real test got
`450 4.3.2 Service currently unavailable` at RCPT. A Google probe got
`554 Relay access denied` from the real smtpd.

### Cause

At about 21:00 on 2026-12-01 the tuppence playbook was run. Its old
`mailgateway` role rsynced `tuppence.ie/gateway/` over `/opt/mailgateway`,
replacing the extracted gateway with the pre-extraction, `emailaddress.ie`-only
version:

- `relay_domains` was hardcoded to `emailaddress.ie`, so
  `in.publicinformation.ie` was rejected with `554`.
- postscreen deep protocol tests were enabled, so each new client IP got one
  `450` before being allowed to retry. Large providers rotate IPs, so iCloud and
  Gmail retries kept hitting a fresh `450`.
- `routes.json` was absent, so the relay had no Froide route at all.

The same day's `household-inbox` deploy also omitted the shared `mail-delivery`
network. The extracted relay posts the `emailaddress.ie` route to
`http://adapter:3000/webhook`, so that route failed with `fetch failed` and
`451` until the adapter was reattached.

The mailgateway role's build stamp made the first recovery attempt reuse the
old images: `/var/lib/mailgateway/build-sha` was written by the last legitimate
deploy and still matched the controller source, even though the running images
had been rebuilt from the tuppence tree. Deleting the stamp forced a rebuild.

### Fix

1. Redeploy the extracted gateway from `mailgateway-deploy` at `85e305b`.
2. `rm -f /var/lib/mailgateway/build-sha`, then rerun the playbook to force the
   image rebuild.
3. Reattach the household adapter to `mail-delivery`:
   `docker network connect --alias adapter mail-delivery household-inbox-adapter-1`.
4. Run the gateway smoke test; both routes must return 2xx.

The next iCloud retry was accepted with `250 2.0.0 stored`, the relay logged
`delivery_status: 200`, and Froide stored the message.

### Prevention

Status as of 2026-12-03: the items below are on branches, pending merge and
deploy. Production is still in its 2026-12-02 recovery state.

- The extracted `mailgateway` repo is the source of truth for the gateway. The
  tuppence branch `fix/remove-old-mailgateway` (faefd189) removes the old
  `mailgateway` role and the `gateway/` tree, so the tuppence playbook can no
  longer write `/opt/mailgateway`. The regression write-up and the superseded
  marking on the old runbook are in 48f39d32 and ac044b2c. Not merged or
  deployed. See the tuppence doc `docs/2026-12-02-mailgateway-regression.md`.
- The `mail-delivery` attachment for the household adapter is a runtime
  connection until the next tuppence deploy. On the same branch (476a9fae,
  b99aa207) the household-inbox adapter joins the external `mail-delivery`
  network in `docker-compose.yml`, and the role creates the network only if it
  is absent (subnet 10.251.0.0/24). This replaces the runtime
  `docker network connect`. Until that deploy, a container recreation would
  break the `emailaddress.ie` route again.
- Mailgateway branch `feat/image-ctx-label` (09b0eab, d913a89, 1b34664; not
  merged, not deployed, no gateway deploy this round):
  - Images carry the label `ie.gingertechie.mailgateway.build-ctx`, equal to
    the build stamp. Until `feat/image-ctx-label` is deployed, still delete
    `/var/lib/mailgateway/build-sha` before redeploying after a foreign deploy
    (production runs 85e305b, which only checks the stamp). After it is
    deployed, the deploy detects a label mismatch and rebuilds by itself. After `up`
    the play fails if the running containers don't match (d913a89). Image-label
    and container checks are safe under `--check` (d913a89).
  - The health alarms (1b34664) run from the existing 10-minute cron and send `/fail` for foreign builds and missing
    relay domains (see Troubleshooting, Gateway).
- The first gateway deploy after these land rebuilds all three images, because
  the running ones are unlabelled. It bounces port 25 once, and
  `in.publicinformation.ie` has no MX fallback, so pick a window. Afterwards,
  still check `relay_domains`, deep protocol tests and `routes.json`.
