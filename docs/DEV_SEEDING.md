# Seeding a real FOI request into local dev

Use this to pull a request you personally submitted (and got a response
to) into your local database, so you can see how it renders in the
frontend without waiting for a real request to work its way through the
system.

## Command

```bash
python manage.py seed_own_foi_request path/to/request.json
```

Requires the standard dev env vars (`GDAL_LIBRARY_PATH`, `GEOS_LIBRARY_PATH`,
`MAGICK_HOME` — see `docs/DEV_SETUP.md`) and Elasticsearch running
(`docker compose -f compose-dev.yaml up -d`), since saving the request
triggers a search-index update.

The command creates:
- a `FoiRequest` with `status=resolved`, tied to your chosen local user
- the outgoing request message (`kind=import`, so it's clearly not routed
  through the real email pipeline)
- the incoming response message
- any attachments you point it at (e.g. the response letter as a PDF)

It does **not** send any real email — messages are built directly with
`kind=MessageKind.IMPORT` and saved, bypassing `FoiMessage.send()`.

It does not synthesize `FoiEvent` timeline entries (e.g. "became overdue"),
so the request's history sidebar will be sparse — the messages themselves
are what you're checking.

## JSON format

```json
{
  "title": "Records relating to X",
  "public_body": "Department of X",
  "user_email": "dave@publicinformation.ie",
  "request_date": "2026-01-10T09:00:00+00:00",
  "request_text": "Under the Freedom of Information Act 2014, I am requesting...",
  "response_date": "2026-02-04T14:30:00+00:00",
  "response_text": "Dear Mr X, please find attached...",
  "resolution": "successful",
  "public": true,
  "attachments": ["/absolute/path/to/response-letter.pdf"]
}
```

Field notes:
- `public_body` — matched by case-insensitive substring against `PublicBody.name`,
  or by numeric pk. If it matches more than one body, the command lists the
  candidates so you can be more specific or pass the pk.
- `user_email` — defaults to `dave@publicinformation.ie` (the local admin
  account) if omitted.
- `request_date` / `response_date` — ISO 8601. Naive datetimes are assumed
  UTC.
- `resolution` — one of: `successful`, `partially_successful`, `not_held`,
  `refused`, `user_withdrew_costs`, `user_withdrew`.
- `attachments` — optional list of absolute file paths (e.g. the PDF you
  saved from the real response email).

## Re-running

The command is not idempotent — running it twice with the same JSON creates
two separate requests. If you're iterating on how a request looks, delete
the previous one first (via `python manage.py shell` or Django admin) rather
than re-running blindly.

Keep your JSON files locally (e.g. in a gitignored `seed-data/` directory)
since they'll likely contain real personal correspondence — don't commit
them to the repo.
