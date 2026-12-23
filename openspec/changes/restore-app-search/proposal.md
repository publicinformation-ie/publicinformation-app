# Proposal

## Why

Production search has been off since Elasticsearch was retired to free memory. The effect is wider than text search: the request list, the public body directory and their feeds show "Search is unavailable" or come out empty even when nobody has typed a query. The shared Meilisearch gateway that was to replace it is now live and answering reliably for the website, but the app does not call it.

## What Changes

- The request list and public body directory work again without any search engine: listing, filters, facets, sorting and pagination come from Postgres.
- Request text search returns, using the shared search gateway to find matches and Postgres to decide what may be shown.
- Public body search matches names and alternative names in Postgres, and honours the filters and facets it currently ignores in production.
- Request feeds list items again.
- The app publishes public requests to a new `app-requests` scope in the gateway, removes them when they stop being public, and reconciles the whole scope nightly.
- If the gateway is down, browsing keeps working and text search says it is unavailable. `GET /api/v1/request/search/?q=…` and text-search feeds then answer 503 instead of an empty 200. **BREAKING** for API callers that treat the empty 200 as success.

Not in this change:

- Document page search. Indexing OCR text needs its own privacy review; it keeps the current notice.
- Showing app requests in the website's search.
- Search inside "Your requests", saved-search alerts and OpenRefine reconciliation.
- Removing Elasticsearch from dev and CI. Document search code still needs it there.

## Capabilities

### New Capabilities

- `foi/request-search`: listing, filtering and text search of public FOI requests across web pages, feeds and the API, including behaviour when text search is unavailable.
- `foi/request-search-index`: which request content is published to the shared search service, and how it is kept current and withdrawn.
- `public-bodies/directory-search`: listing, filtering and name search of public bodies in the directory and the API.

### Modified Capabilities

None. No existing spec covers search.

## Impact

- **Code:** `froide/helper/search/`, list views, filters, feeds and API views in `froide/foirequest/` and `froide/publicbody/`, `froide/settings.py`, and a new fork-only app for the gateway client and indexing.
- **API:** `request/search/` and `publicbody/search/` return real results and facets with the same response shape. The 503 case is new.
- **Frontend:** the similar-request step in the request wizard must handle the 503.
- **Infrastructure:** one new scope and two new keys in `infra/ansible/roles/search`, new variables in the app's env file. No gateway code change and no new container.
- **Dependencies:** none added. `requests` is already used.
- **Docs:** `docs/INTEGRATION.md`, `docs/PRODUCTION_DEPLOY.md`, `docs/STATUS.md`.
