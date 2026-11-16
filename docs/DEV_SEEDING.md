# Publishing off-platform FOI requests

Requests that were sent to a public body outside publicinformation.ie — and
whose response arrived by email — are published through a two-step web UI at
`/seed/`. The old `seed_foi_requests` management command and its JSON
manifest format were removed on 2026-07-29; this is now the only path.

## Who can use it

Anyone with `is_trusted` set on their account (Django admin, User → Trusted;
`/admin/` in dev, a secret path set by `DJANGO_SECRET_URLS` from the vault in
production). Other logged-in users get a 403; anonymous users are sent to login. Do not use a superuser account: seeded requests are
publicly attributed to their owner.

## Step 1 — record the request (`/seed/new/`)

Title, public body (autocomplete), the date you sent it, and the request text.
Submitting creates a **hidden** request (`public=False`) with a generated
`web-<uuid4>` reference and one outgoing message. Nothing is visible to the
public yet.

## Step 2 — attach the response (`/seed/<pk>/response/`)

Response date, response text, outcome, the PDFs, and the attestation
checkbox. Submitting creates the response message, attaches the files, and
publishes the request in one transaction.

Requirements on the files:

- **PDF only**, and every PDF must contain selectable text. A scan with no OCR
  text layer is rejected by filename and nothing is published — there is no
  override, because filingcabinet would publish it as a blank document page.
- **Redaction happens before upload.** The attestation checkbox is the only
  gate; there is no staff review queue.

## Resuming and drafts

A request created in step 1 but not finished is listed at `/seed/`, linked
from the account page. Published requests never appear there.

## Limitations

- One request at a time; there is no bulk import path.
- A published request's messages and attachments cannot be edited here — their
  Document pages have public URLs that must stay stable.
