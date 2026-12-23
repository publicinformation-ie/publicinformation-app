# Design

## Context

See proposal.md for motivation. Checked on 2026-12-22:

- `Production` sets `FROIDE_SEARCH_ENABLED = False` (`froide/settings.py`). `BaseSearchView.get()` then calls `get_without_search()`, which renders the notice. This happens with or without a query.
- Production has 5 public requests. The website's data repo has 883 public bodies; the app's directory is of similar size.
- The gateway is healthy at `/v1/health` and answered three live queries through the website's adapter in 0.10–0.20 s. It holds seven `web-*` scopes and no app scope.
- Gateway limits that matter here: filters are only `body`, `status`, `year` and dates; at most 50 results per page; `q` at most 200 characters; text over 20,000 characters is cut; a query with no real word returns a non-zero `total` with no results; an empty rebuild is refused.
- The gateway and the app run on the same VPS. The gateway listens on `127.0.0.1:8095`.
- The app's filters are richer than the gateway's (tags, campaigns, organisations, overdue, fees, project duplicates).
- The gateway design (2026-12-11) already approved a public `app-requests` scope and deferred `app-documents`.

## Goals / Non-Goals

**Goals:**

- Postgres is the only authority on what may be shown.
- Listing never depends on the gateway.
- Little divergence from upstream files; fork code lives in its own app.

**Non-Goals:**

- Matching Elasticsearch's ranking or analysers.
- Changing the gateway's code or contract.
- Returning a signed-in user's private requests from text search. The index is public-only, so text queries return public requests for everyone.

## Decisions

### 1. The gateway finds, Postgres decides

For a text query the app asks the gateway for ranked request ids, then runs the normal Postgres queryset restricted to those ids. Visibility, filters, facets, sorting and counts are all Postgres. Without a query the gateway is not called.

- *Alternative: do everything in the gateway.* It would need many app-specific filters added to a shared service, and visibility would depend on a copy.
- *Alternative: Postgres full-text search only.* Simplest at 5 requests, and it was seriously considered. Rejected because searching redacted message text needs a stored, maintained copy of that text anyway, and the shared scope is the approved route to later showing app requests in the website's search. It remains the fallback if the gateway proves a poor fit: only the id lookup would change.

### 2. Cap matches at 200

The client reads up to four pages of 50 and stops early when a page is empty or all matches are read. It then filters in Postgres. Below 200 matches results are exact. Above that, a narrow filter can miss lower-ranked matches, so the count is marked incomplete. Revisit when public requests pass about 1,000.

The client also cuts `q` to 200 characters, and treats a query with no results but a non-zero `total` as no matches.

### 3. Public bodies stay in Postgres

The directory is small and the names are short. Each query word is matched against `name` and `other_names`, accent-insensitively using Postgres `unaccent` (a migration enables the extension). There is no typo tolerance. An `app-bodies` scope would add sync work and duplicate the existing `web-bodies` scope.

### 4. Database mode is chosen by the existing flag

`FROIDE_SEARCH_ENABLED = False` keeps meaning "no Elasticsearch". In that mode, views that support it use a database queryset and a database filterset; others keep the notice. The hook is `get_without_search()`, already overridden by "Your requests". Dev and CI keep Elasticsearch by default, and developers can set the flag to false to run what production runs.

The database filtersets subclass the current ones, reusing field declarations and replacing only the methods that build Elasticsearch queries. Facets use grouped counts returned in the bucket shape `SearchManager.get_facets()` already accepts.

*Alternative: remove Elasticsearch now.* Document search still depends on it, so this would force the deferred decision about documents. This change settles the direction for requests and bodies and makes that removal smaller later.

### 5. New app `froide/search_gateway/`

It holds the HTTP client, the document builder, the Celery tasks, the signal handlers and a `sync_search_gateway` command. It follows the layout of `froide/tem_status/`. Settings, read through `values.Value` and so prefixed `DJANGO_` in the env file:

| Setting | Effect when empty |
|---|---|
| `SEARCH_GATEWAY_URL` | Text search unavailable, no indexing |
| `SEARCH_GATEWAY_READ_KEY` | Text search unavailable |
| `SEARCH_GATEWAY_INGEST_KEY` | No indexing |

The app uses `http://127.0.0.1:8095`, so visitors' queries do not leave the VPS. The client allows 3 seconds in total across all pages of one search. It logs the status or error type, never keys or query text.

### 6. What is indexed

A dedicated builder produces the record; the Elasticsearch text template is not reused because it lists attachment names without checking approval.

| Field | Value |
|---|---|
| `id` | `app-requests:<pk>` |
| `title` | request title |
| `text` | redacted description, tags (not internal `$` ones), then for each non-hidden, non-draft message its redacted subject, redacted text and approved attachment names |
| `url` | absolute request URL |
| `date`, `year` | first message date |
| `body` | public body name |
| `status` | resolution label if resolved, otherwise status label |

Requester names are not added as a field. In very long threads, text past 20,000 characters is not searchable.

One queryset function defines "listable" and is used by lists, feeds, API and indexing, so they cannot drift apart. It starts from `FoiRequest.published`, drops requests with `same_as`, and applies `exclude_practice_requests`.

### 7. Prompt updates plus a nightly replacement

Saving or deleting a request, message or attachment queues a task after commit with the request id. The task reads the current state and then upserts or deletes, so repeated or reordered tasks are harmless. Queueing uses `on_commit(..., robust=True)`, so a broker fault cannot break a save. A held lock and a failing gateway are counted and retried separately, each for about 6 hours, so waiting for the lock never uses up the failure retries. Backoff is capped at 10 minutes. The nightly run catches anything after that.

A nightly Celery beat task replaces the whole scope with the gateway's rebuild session: start, send batches, commit, poll until `committed`. It aborts if any record is rejected. It follows the gateway's rules on not aborting after a `409` from `start`. With no listable requests the gateway would refuse the empty set, so the task instead deletes the record of every request still in the database, one by one. Requests already deleted from the database rely on their own delete task's retries in that case.

Bulk `QuerySet.update()` calls and changes to tags or body names send no request signal. The nightly run covers them.

Both task types take the same Postgres advisory lock. This meets the gateway's "one producer, one request at a time" rule and stops a rebuild from overwriting a newer update: an update that finds the lock held retries later.

*Alternative: frequent full rebuilds with no signals.* Less code, but every rebuild queues index swaps in an engine shared with the website's 84,000+ records.

### 8. Keys and scope

`roles/search` gains the scope `app-requests` and the keys `app-read` and `app-ingest`, limited to that scope. The app needs the plaintext, so the vault stores `vault_search_app_read_key` and `vault_search_app_ingest_key`, and the scopes template derives the hashes with Ansible's `hash('sha256')` filter. One value per key means they cannot fall out of step.

The website's `web-read` key does not get this scope. A search without `scope` covers every scope the key allows, so adding it would put app requests in the website's results without a decision to do so.

### 9. 503 for unavailable API and feed searches

An empty 200 cannot be told apart from "no matches", and it makes feed readers think items have gone. HTML pages keep status 200 with the notice.

## Risks / Trade-offs

- [Private or unredacted text reaches the index] → One listable-queryset function, a dedicated builder with tests for each excluded content type, a scope only the app can read, and a Postgres check on every result.
- [Text hidden after publication is still in the index] → It can show in snippets until the update task succeeds. Run `sync_search_gateway` by hand to remove it sooner.
- [Database filters differ from the Elasticsearch ones used in dev and CI] → Tests for lists and filters run in database mode, which needs no Elasticsearch.
- [The gateway or engine is down] → Browsing is unaffected; text search reports it. The gateway shares the VPS, so a host failure takes down both anyway.
- [Extra memory on the VPS] → No new container, and the scope adds very few records. Recheck available memory after rollout because app traffic will reach the engine for the first time.
- [Slow gateway ties up web workers] → 3-second total limit per search.
- [Upstream merges touch the same views and filters] → Keep edits in upstream files to small hooks, and record them in `docs/UPSTREAM_SYNC.md`.

## Migration Plan

Merge to `main` first: production checks it out from GitHub. Both vault keys must exist before any full playbook run.

1. Deploy `--tags search,caddy`. Check that health lists `app-requests`, that the web scopes still return results and that each app key is refused on a `web-*` scope.
2. Deploy the app with the gateway settings empty. Lists, filters, feeds and body search return. Text search still shows the notice.
3. Run `sync_search_gateway --dry-run` and have a person read every record for private content. Only once approved, set the URL and ingest key, deploy, and run `sync_search_gateway`.
4. Compare the gateway's `app-requests` count with the dry run, and check that an edit to a test request reaches the index.
5. Set the read key and deploy. Check text search, feeds and the request wizard, and that a hidden message's text leaves the results. Check VPS memory after a day.

**Rollback:** empty the read key and deploy the app to turn off text search only. Empty all three to stop indexing as well; records left in the gateway then go stale until withdrawn or re-synced. Lists keep working in both cases. To withdraw the data, remove the scope from the template, redeploy, and delete the index in the engine. To undo the app change, revert the merge and redeploy; the `unaccent` extension can stay.
