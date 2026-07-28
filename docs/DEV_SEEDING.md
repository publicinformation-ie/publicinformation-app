# Seeding off-platform FOI requests

Publishes FOI requests that were made outside publicinformation.ie — you
submitted them yourself by email and already have the response — as public
request pages on the platform.

## Command

```bash
python manage.py seed_foi_requests path/to/seed-data/ --confirm-reviewed
```

Requires the standard dev env vars (`GDAL_LIBRARY_PATH`, `GEOS_LIBRARY_PATH`,
`MAGICK_HOME` — see `docs/DEV_SETUP.md`) and Elasticsearch running
(`docker compose -f compose-dev.yaml up -d`), since saving a request triggers a
search-index update.

`seed-data/` holds one JSON manifest per request, plus that request's record
files alongside them. Manifests are processed in filename order.

## Flags

- `--dry-run` — resolves every manifest, user and public body and prints what
  would be created or updated, writing nothing. Run this first, always.
- `--confirm-reviewed` — required for a write run. It is your assertion that
  every attachment has already been redacted offline and reviewed for
  third-party personal data. There is no way to un-publish an indexed page.
- `--user EMAIL` — overrides `user_email` in every manifest.

The command refuses to run as a superuser: seeded requests are publicly
attributed to their owning account, so use a dedicated publishing account.

For each manifest the command creates:
- a `FoiRequest` with `status=resolved`, tied to the manifest's user
- the outgoing request message (`kind=import`)
- the incoming response message (`kind=import`)
- the attachments named in the manifest, approved and queued for filingcabinet
  conversion so each PDF becomes a paginated, text-searchable document page

It sends no email — messages are built directly and saved, bypassing
`FoiMessage.send()`. It does not synthesize `FoiEvent` timeline entries, so the
history sidebar is sparse.

## Manifest format

```json
{
  "reference": "own-2026-001",
  "title": "Records relating to hospital waiting lists",
  "public_body": "Department of Health",
  "user_email": "publisher@publicinformation.ie",
  "request_date": "2026-01-10T09:00:00+00:00",
  "request_text": "Under the Freedom of Information Act 2014, I am requesting...",
  "response_date": "2026-02-04T14:30:00+00:00",
  "response_text": "Dear Requester, please find attached...",
  "resolution": "successful",
  "public": true,
  "attachments": ["response-letter.pdf", "records-schedule.pdf"]
}
```

Field notes:
- `reference` — a stable identifier you choose. Written to `FoiRequest.reference`
  and used for idempotency. Never reuse one for a different request.
- `public_body` — case-insensitive substring match on `PublicBody.name`, or a
  numeric pk. Multiple matches abort the run and list the candidates.
- `user_email` — the account that will appear publicly as the requester.
- `request_date` / `response_date` — ISO 8601. Naive datetimes are assumed UTC.
- `resolution` — one of: `successful`, `partially_successful`, `not_held`,
  `refused`, `user_withdrew_costs`, `user_withdrew`.
- `attachments` — paths relative to the manifest file (absolute paths also work).

## Re-running

The command is idempotent on `reference`. Re-running updates the existing
request's title, description, visibility, resolution and costs. It does **not**
rebuild messages or attachments — once seeded, those may already have published
document pages whose URLs must not change. To change attachments, delete the
request in the admin and re-seed.

Keep manifests and record files out of the repo (e.g. a gitignored
`seed-data/`) — they contain real correspondence.

## Text-extraction pre-check

Before writing anything, every PDF named in a manifest is tested for
extractable text with `pypdf` — the same extractor filingcabinet uses. Any PDF
that yields none is listed by filename and the whole run aborts with nothing
written.

There is no override flag. A scanned PDF would publish as a document page with
no text: invisible to site search and to search engines, and indistinguishable
from a working page. Remove it from its manifest and keep a note of it; OCR is
a later phase.

## Document conversion

Each PDF attachment is queued for filingcabinet conversion via
`FoiAttachment.create_document()`. In production that runs on the Celery
`document` queue — check it drained before announcing anything (see
`docs/PUBLISH_FOI_RESPONSES.md`).

Page *thumbnails* need ImageMagick on the host (via `wand`); page *text* does
not. A host without ImageMagick still produces searchable documents, just
without page previews.
