# foi/request-search Specification

## Purpose
Lets anyone browse, filter and search public FOI requests on the site, through feeds and through the API, and keeps browsing available when text search is not.

## Requirements

### Requirement: Public requests can be browsed without text search

The system SHALL list public FOI requests, newest activity first and paginated, without depending on the search service.

#### Scenario: Request list with no query

- **WHEN** a visitor opens the request list without a search term
- **THEN** public requests are listed with the most recent message first and no "search is unavailable" notice

#### Scenario: Search service is down

- **WHEN** the search service cannot be reached and a visitor opens the request list without a search term
- **THEN** the list is shown exactly as when the service is available

### Requirement: Only listable requests are returned

Request lists, feeds and API search SHALL return only requests that are public now, are FOI requests, are not marked as the same as another request, and are not addressed to the practice public body. This SHALL hold whatever the search service returns.

#### Scenario: Request made private after indexing

- **WHEN** a request is made non-public and the search service still returns it as a match
- **THEN** it does not appear in results, counts or facets

#### Scenario: Practice request

- **WHEN** a request is addressed to the practice public body
- **THEN** it is never listed

### Requirement: Requests can be filtered

The system SHALL apply the request filters offered by the list page and by the search API, alone, combined with each other, and combined with a text query. Filtering by a category or classification SHALL include its descendants.

#### Scenario: Filter without a query

- **WHEN** a visitor filters the list by jurisdiction and status
- **THEN** only requests matching both are listed

#### Scenario: Filter with a query

- **WHEN** a visitor searches for a term and filters by jurisdiction
- **THEN** only requests that match the term and belong to that jurisdiction are listed

#### Scenario: Parent category

- **WHEN** a visitor filters by a category that has child categories
- **THEN** requests to bodies in the child categories are included

### Requirement: Requests can be searched by text

The system SHALL find requests whose published content contains every word of the query, ordered by relevance unless the visitor chooses another sort order.

#### Scenario: Match in a message

- **WHEN** a visitor searches for a word that appears only in a published message of a request
- **THEN** that request is in the results

#### Scenario: Chosen sort order

- **WHEN** a visitor searches with a sort order selected
- **THEN** matching requests are shown in that order instead of by relevance

#### Scenario: Query with nothing to search for

- **WHEN** the query is a single character or only punctuation
- **THEN** the page reports no results and does not list every request

#### Scenario: Request number

- **WHEN** a visitor searches the list page for the number of an existing request
- **THEN** they are redirected to that request as before

### Requirement: Match highlights are safe to display

The system SHALL show an excerpt with matched words emphasised, and SHALL escape all other markup in it.

#### Scenario: Markup in request text

- **WHEN** a matching request contains HTML or script markup
- **THEN** the excerpt shows it as text and the browser does not interpret it

### Requirement: Broad searches are bounded and say so

The system SHALL limit a text search to the 200 most relevant matches, and SHALL indicate when that limit was reached.

#### Scenario: More matches than the limit

- **WHEN** a query matches more than 200 indexed requests
- **THEN** the results come from the 200 most relevant matches and the displayed count is marked as incomplete

### Requirement: Unavailable text search is reported as unavailable

When a text query cannot be answered because the search service is unconfigured, unreachable, failing or too slow, the system SHALL say so and SHALL NOT present it as an empty result.

#### Scenario: Web page

- **WHEN** a visitor searches by text while the service is unavailable
- **THEN** the page shows the unavailable notice with a link to browse all requests

#### Scenario: API or feed

- **WHEN** a client sends a text query to the search API or a feed while the service is unavailable
- **THEN** the response is 503 with a `Retry-After` header

#### Scenario: Request wizard

- **WHEN** the similar-request step gets a 503
- **THEN** it says search is unavailable and the visitor can still continue with their request

#### Scenario: Slow service

- **WHEN** the search service does not answer within 3 seconds in total
- **THEN** the system stops waiting and treats it as unavailable

### Requirement: Facets reflect the listed requests

Where the list page or API shows facet counts, the counts SHALL be computed over the listable requests matching the query and the other active filters.

#### Scenario: Jurisdiction counts

- **WHEN** a visitor searches for a term
- **THEN** each jurisdiction count equals the number of results shown after selecting that jurisdiction

### Requirement: Request feeds contain requests

Request list feeds SHALL contain the same requests as the list page for the same filters and query.

#### Scenario: Feed for a jurisdiction

- **WHEN** a feed reader fetches the feed for a jurisdiction that has public requests
- **THEN** the feed has an item for each request on the first page of that list
