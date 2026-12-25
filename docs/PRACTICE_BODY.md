# The practice public body

## What it is and why

New users' first FOI request would otherwise also be their first use of the
software, sent to a real Irish public body that is obliged to process it —
a bad place to discover you misunderstood the wizard, addressed the wrong
authority, or wrote a request that cannot be answered. `/practice/` sends a
request to a fake authority ("Practice Authority (simulation — not a real
public body)") that auto-responds with a realistic two-stage FOI decision —
an acknowledgement, then (a few minutes later) a decision letter, schedule
of records, and redacted record — over the **real** mail pipeline. That
last part is deliberate: because the loop is a genuine send/receive
round-trip through Scaleway TEM and emailconnect, it doubles as a
continuous canary for outbound and inbound mail delivery, not just an
onboarding feature.

Design rationale, alternatives considered, and the non-goals below are
covered in full in
`docs/superpowers/specs/2026-07-25-practice-public-body-design.md` (local-only;
`docs/superpowers/` is gitignored, as are the plan/spike files cited below).

## The three units

- **`froide/practice/`** — the Django app. Owns the practice body's seed
  data (`management/commands/seed_practice_body.py`), the identity
  constants every other piece keys on (`constants.py`), the `/practice/`
  entry point (`views.py`: preselects the body, forces `public=False`,
  enforces the per-user cap on GET and POST), the cap logic (`cap.py`),
  and the exclusion predicates (`predicates.py`) that keep the body out of
  search, the directory, and ORM-backed surfaces (DRF API, sitemap,
  homepage counts). Knows nothing about how the responder is implemented.
- **`practice-responder/`** — a standalone container. Plain Python, stdlib
  only at runtime, no Django import, no access to the application
  database. Its entire contract is: HTTP payload in, SMTP out. It is
  deliberately separate so it fails independently of the app — a practice
  request that never gets answered is then a real signal about the mail
  pipeline, not merely about onboarding. See `practice-responder/README.md`
  for its own reference (endpoints, config, security controls, tests).
- **Infra** — `infra/ansible/roles/froide/templates/compose-prod.yaml.j2`
  runs the responder as a `127.0.0.1`-only container (same constraint as
  db/redis/elasticsearch — never bind it to `0.0.0.0`); the Netdata role
  (`infra/ansible/roles/netdata/templates/practicequeue.*`,
  `health-practicequeue.conf.j2`) charts queue depth and alarms on
  overdue rows.

## Data flow

```
User → /practice/ (PracticeRequestView: body preselected, public=False forced, cap checked)
     → CreateRequestService → send_foi_mail() → Scaleway TEM
     → practice@in.publicinformation.ie
     → emailconnect.eu → the EXISTING emailconnect_adapter webhook (froide/emailconnect_adapter/views.py)
       → recipient == practice address? → practice_forward.forward_to_practice_responder()
         → POST http://127.0.0.1:8090/inbound?token=… (loopback only, not internet-reachable)
     → guard: recipient == practice address; reply target (the "Reply To:" line
       Froide embeds in the body, else the sender) matches *@in.publicinformation.ie
     → stage 1: acknowledgement sent inline via TEM
     → SQLite row written to queued_reply, send_after = now + DECISION_DELAY_SECONDS (default 180s)
     → ticker thread (every TICK_SECONDS, default 15s) → stage 2: decision letter + 3 PDFs via TEM
     → both replies addressed to the request's <secret>@in.publicinformation.ie
     → emailconnect → the same emailconnect_adapter webhook → process_mail
     → FoiMessage rows appear on the user's request
```

Two things worth calling out because they differ from how the design spec
originally imagined this:

- **No dedicated Caddy route or second emailconnect route.** The practice
  body rides the same `in.publicinformation.ie` domain and the same
  emailconnect webhook as real FOI mail (see Task 11). The webhook view
  branches on recipient address and forwards to the responder over
  loopback (`froide/emailconnect_adapter/practice_forward.py`) instead of
  emailconnect routing to it directly. A responder outage therefore never
  takes down the real inbound webhook it shares a view with — the forward
  call is caught and logged, not raised.
- **Threading needs no header manipulation.** The responder replies to the
  request's secret address, and Froide matches inbound mail on recipient —
  the mechanism established by the emailconnect payload spike
  (`docs/superpowers/spikes/emailconnect-payload/RESULTS.md`).

## Only usable through `/practice/`

The practice body is `confirmed=True`, so ordinary request creation could
otherwise select it by ID or slug. It is rejected there:

- **Web form** (`/make-request/`, including drafts, batch requests and new
  users): a 400 form error that points to `/practice/`
  (`practice_body_error` in `predicates.py`, called from
  `MakeRequestView.check_publicbodies`; `PracticeRequestView` overrides it).
- **API** (`POST /api/v1/request/`): the body is not a valid choice for
  `publicbodies` (400).

- **"Request this too"** (`make_same_request`): refused with a 400.
- **A GET of `/make-request/`** with the practice body named in the URL
  redirects to `/practice/`.

For the request page's script (fetch) submissions, `/practice/` answers the
limit and an expired login with JSON form errors.

The request page's forms post to `/practice/` when `is_practice` is set, so
that the cap and `public=False` apply to submissions from the page. `/practice/`
does not offer "save as draft", because drafts are sent through the ordinary
view.

## A practice request stays private

A practice request can't be made public, by the requester or by staff
(`PATCH` on the API does not change `public`).

- `FoiRequest.make_public()` does nothing for a practice request, and
  `determine_visibility()` keeps it private.
- The "make public" button is not shown on the request page or in "My
  requests". A direct POST is answered with a message.
- Publishing a project leaves its practice requests private and says so.
  The "publish selected requests" action refuses a selection that includes
  one.
- Django admin, requests: the "Publish" and "Unpublish permanently" actions
  and "Publish project and all requests" skip practice requests and say so.
  The change form refuses to save a practice request as public.
- Django admin, public bodies: "Replace public bodies with…" refuses the
  practice body as source or target, and the practice body cannot be deleted
  (single or bulk). Other admin changes to the body are not restricted.
- `/seed/` does not accept the practice body.

The rule follows the request's public body and that body's `is_practice`
marker in `extra_data`. Staff can lift it by removing the marker by hand:
its requests then count as ordinary requests. Writes that bypass the paths
above (a shell, including deleting the body, or `queryset.update()` in new
code) are not guarded. Practice requests that are already public in the
database are not migrated.

## Operational commands

**Seed the practice body** (idempotent, safe to re-run):

```bash
python manage.py seed_practice_body
```

Requires the Ireland jurisdiction to already exist (`seed_ireland_law`
first) — it looks up `Jurisdiction.objects.get(slug="ireland")` and raises
`CommandError` if that's missing.

**Check the queue** (on the production host, inside the responder's data
volume — path is `{{ data_dir }}/practice-responder/practice.sqlite3`,
i.e. `/mnt/data/practice-responder/practice.sqlite3`):

```bash
sqlite3 /mnt/data/practice-responder/practice.sqlite3 \
  'select id, status, send_after, attempts, last_error from queued_reply order by id desc limit 20;'
```

**Read the logs:**

```bash
docker compose -f /mnt/data/froide/compose-prod.yaml logs practice-responder --tail 200 -f
```

**Health check** (loopback only, run on the host):

```bash
curl 127.0.0.1:8090/healthz
# {"status": "ok", "pending": <int>, "overdue": <int>}
```

**Restart the responder** (proves the restart-survival property the
SQLite queue exists for — a restart with a pending row must not lose or
duplicate the eventual send):

```bash
docker compose -f /mnt/data/froide/compose-prod.yaml restart practice-responder
```

**Netdata** (charts `practice.queue_depth`, alarm
`practice_queue_overdue`, warn ≥1 / crit ≥2 replies overdue by >10
minutes): bound to `127.0.0.1:19999` only —
`ssh -L 19999:127.0.0.1:19999 root@<vps-host>`, then
`http://127.0.0.1:19999`.

## Failure modes and where each shows up

The dangerous failure is silent: the acknowledgement lands, the decision
letter never does, and the user concludes the platform is broken. Check in
this order — the failure will be in one of these three places by
construction:

1. **`docker compose logs practice-responder`** — a send failure (SMTP
   auth, TEM outage, etc.) logs there when it happens.
2. **`sqlite3 …/practice.sqlite3 'select id,status,last_error from queued_reply'`**
   — a retained failed row: TEM send failures mark the row `failed` and
   keep the error rather than deleting it, so failures are inspectable
   rather than invisible.
3. **Netdata's `practice.queue_depth` chart**, overdue dimension — a
   row stuck `pending` past its `send_after` for more than 10 minutes
   trips `practice_queue_overdue`. Because this is a genuine round-trip,
   a stuck queue is also a real signal about the production mail
   pipeline generally, not merely about onboarding.

Other things to rule out first: the global `HOURLY_SEND_LIMIT` (default
60/hour) is a hard stop independent of Django's per-user cap — a burst of
practice traffic can trip it and leave rows queued with no error, which
looks like case 2 above but isn't a send failure so much as a rate limit;
and the reply-target allowlist (`*@in.publicinformation.ie`) silently
drops replies to anything else, which should never trigger in normal use
but would explain a request that never gets its `FoiMessage` at all if the
allowlist and `FOI_EMAIL_DOMAIN` ever drift apart.

## What is deliberately not built

Out of scope by design, reasonable as a later phase:

- Refusal and part-grant scenario variants (every practice decision is
  the same fully-granted outcome).
- A scheduled synthetic practice request as an automated canary (today
  the canary effect only fires when a real user practices).
- Auto-expiry or reaping of old practice requests.
- Anonymous (non-logged-in) practice requests — `/practice/` requires
  login.

## Where the practice address is defined

Three places, which **must change together** if the address ever does:

- `froide/practice/constants.py` — `PRACTICE_BODY_EMAIL`, the single
  source of truth on the Django side (also used by
  `emailconnect_adapter/practice_forward.py` to recognise inbound mail
  for the practice body, and by `seed_practice_body` to set the
  `PublicBody`'s email).
- The responder's `PRACTICE_ADDRESS` env var
  (`infra/ansible/roles/froide/templates/compose-prod.yaml.j2`, sourced
  from `practice_body_email` in
  `infra/ansible/group_vars/all/vars.yml`) — the address it treats
  requests as arriving from, and (via `FROM_ADDRESS`, defaulted to the
  same value) the address it replies from.
- `DJANGO_FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS` — `in.publicinformation.ie`
  is on the allowlist (see `docs/PRODUCTION_DEPLOY.md`'s sandbox gate
  section) so the app may mail the practice body whenever
  `FOI_REAL_BODY_SENDING_ENABLED` is `false` (it is currently `true`, so the
  allowlist is bypassed and this entry only matters after a rollback). This is a deliberate
  widening of the outbound allowlist; no real public body uses an address
  at that domain.

There is no dedicated TEM sender domain or emailconnect route for the
practice body — it rides on the same `in.publicinformation.ie` domain and
webhook as real FOI mail (see the data flow section above and Task 11 of
`docs/superpowers/plans/2026-07-25-practice-public-body.md`).
