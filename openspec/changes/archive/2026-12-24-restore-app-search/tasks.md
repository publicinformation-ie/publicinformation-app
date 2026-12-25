# Tasks

All tests in groups 1–5 run with `FROIDE_SEARCH_ENABLED=False` and must pass without Elasticsearch.

## 1. Database listing foundation

- [x] 1.1 Add the single "listable requests" queryset function (design decision 6). Verify with tests covering private, non-FOI, `same_as` and practice requests.
- [x] 1.2 Extend the no-Elasticsearch path in `froide/helper/search/views.py` so a view can supply a database queryset, filterset and facets, with the notice as the default. Verify that document search still shows the notice and "Your requests" is unchanged (existing tests in `test_search_disabled.py`).
- [x] 1.3 Add a facet helper that returns grouped counts in the bucket shape used by `SearchManager.get_facets()`, leaving out each facet's own filter. Verify with a unit test on two facets.

## 2. Public body directory

- [x] 2.1 Add a migration enabling Postgres `unaccent`, first confirming that the production database user may create it. Verify the migration applies to a fresh test database.
- [x] 2.2 Add name matching over `name` and `other_names`: all words, partial words, accent-insensitive, names starting with the query first. Verify with a test for each scenario in the spec.
- [x] 2.3 Add the database filtersets for the directory and the API, including descendants of categories, classifications and regions. Verify with a test per filter and one combined test.
- [x] 2.4 Switch the directory page to the database path with facets. Verify page, pagination and facet tests, and replace the directory's "unavailable" test.
- [x] 2.5 Switch `publicbody/search/` to the same filters, matching and facets, keeping the response shape. Verify the existing response-shape test, updated for real facets, and check the wizard's body picker in a browser.

## 3. Request list and feeds

- [x] 3.1 Add the database request filterset covering every filter in `BaseFoiRequestFilterSet`, including overdue, fee, campaign "none" and hidden project duplicates. Verify with a test per filter and one combined test.
- [x] 3.2 Switch the request list and its path-filter URLs to the database path with default sort, jurisdiction facet and number redirect. Verify with tests for each.
- [x] 3.3 Switch the RSS and Atom feeds. Verify that a jurisdiction feed holds the same requests as the list page, and replace the empty-feed test for requests.
- [x] 3.4 Switch `request/search/` without `q` to the database path. Verify the response shape, paging and that private requests are absent.

## 4. Text search through the gateway

- [x] 4.1 Create `froide/search_gateway/` with settings and a search client: 200-match cap, 200-character limit, stop on an empty page, 3-second total limit, one "unavailable" error for every failure. Verify with mocked HTTP tests for success, paging, cap, browse-mode reply, 401, 429, 503, timeout and missing settings, and check that no key or query text is logged.
- [x] 4.2 Add highlight handling that escapes everything except the match tags. Verify with a test containing script markup.
- [x] 4.3 Use the client for text queries on the list page, the feeds and `request/search/`, keeping relevance order unless a sort is chosen, and marking capped counts as incomplete. Verify with tests, including a gateway match that is now private.
- [x] 4.4 Report unavailability: notice with a browse link on pages, 503 with `Retry-After` for API and feeds. Verify with a test for each.
- [x] 4.5 Show the unavailable message in `similar-request-search.vue` on error and let the visitor continue. Verify with `pnpm run lint` and a browser check against a stopped gateway.
- [x] 4.6 Update `docs/INTEGRATION.md` (search endpoints, feeds, the 503) and regenerate the OpenAPI schema with `make openapi`. Verify the schema diff contains only intended changes.

## 5. Indexing

- [x] 5.1 Add the record builder. Verify with tests that private requests, hidden messages, drafts, unapproved attachment names and unredacted text never appear, and that the record satisfies the gateway's field rules.
- [x] 5.2 Add the update task with the advisory lock and retries, and the after-commit signal handlers for requests, messages and attachments. Verify tests for create, new message, made private, delete, lock held, gateway down (the save succeeds) and not configured (no calls).
- [x] 5.3 Add the full replacement as the `sync_search_gateway` command and a nightly beat entry in `Production`, at a time that avoids the website's 03:00 UTC rebuild. Verify tests for success, rejected record, `409` on start, failed commit and no listable requests.
- [x] 5.4 Run the client, updates and full replacement against a local gateway using its `compose.test.yaml` engine and an `app-requests` scope. Verify that a request is found by a word in a reply, and is gone after it is made private.

## 6. Infrastructure

- [x] 6.1 Add the `app-requests` scope and the `app-read` and `app-ingest` keys to `roles/search`, with hashes derived from the vault values, assertions that both keys are set and differ, and README entries. Verify that the rendered `scopes.yaml` loads in the gateway's `load_config` and that the web entries are unchanged.
- [x] 6.2 Add the three gateway settings to the app's `env.j2`, each able to be left empty. Verify with an Ansible check-mode run that no secret is printed.
- [x] 6.3 Update `docs/PRODUCTION_DEPLOY.md` with rollout, rollback and re-sync steps, `docs/UPSTREAM_SYNC.md` with the changed upstream files, and `docs/DEV_SETUP.md` with how to run in database mode. Verify the documented dev commands by running them.

## 7. Rollout and integration checks

Each production deploy needs the maintainer's go-ahead.

- [x] 7.1 Run the full test suite and lint. Verify no new failures compared with `main`.
- [x] 7.1a Leave internal (`$`-prefixed) moderation tags out of the indexed text. Verify with a test that a public tag is present and an internal one is absent.
- [x] 7.1b Keep retrying index updates for at least 6 hours, for both a held lock and a failing gateway, counting the two separately so that waiting for the lock never uses up the failure retries. Keep the 15-minute freshness requirement once the gateway is back. Verify with tests for both counters and their limits.
- [x] 7.1c Add `sync_search_gateway --dry-run`: print the exact records that would be sent, without needing gateway settings, taking the lock or calling the gateway. Verify with a test that no client is built, and that the output equals what a sync sends.
- [x] 7.1d Add `no_log: true` to the froide role's `.env` task. Reorder `docs/PRODUCTION_DEPLOY.md` and `design.md` so the text is reviewed with the dry run before anything is sent, and state that the vault keys must exist before any full playbook run and that production deploys `main`. Verify with an Ansible syntax check.
- [x] 7.1e Independent review of the whole change, then the full test suite and lint. Verify no new failures compared with `main`.
- [x] 7.1f Maintainer: add both app keys to the vault, then commit (without `.claude/` and `.github/{agents,hooks,skills}`), open a PR and merge to `main`. Verify CI passes.
- [x] 7.2 Migration plan step 1: from a clean `main`, deploy the scope and keys. Verify health lists `app-requests`, a website search still works, and each app key is refused on a `web-*` scope.
- [x] 7.3 Step 2: deploy the app with gateway settings empty. Verify that the request list, directory, filters and feeds show content in production.
- [x] 7.4 Steps 3 and 4: run the dry run in production and review the text of every request for private content. Only once approved, enable indexing and sync. Verify that the counts match and that an edit to a test request reaches the index.
- [x] 7.5 Step 5: enable text search. Verify the page, API, feed and wizard, and that hiding a message on a test request removes its text from search results, then record available memory on the VPS after a day of use. (Done 2026-12-24: the 01:30 UTC nightly sync committed 5 documents, `app-requests` holds 5, and 1,501 MB of 3,819 MB memory was available after about 29 hours.)
- [x] 7.6 Update `docs/STATUS.md`: app search restored, and what is left (document search decision, then Elasticsearch removal). Verify the entry matches what was deployed.

## Workflow follow-up

- Archive the change after rollout is verified.
