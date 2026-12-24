# public-bodies/directory-search Specification

## Purpose
Lets visitors, the request wizard and API clients browse, filter and find public bodies by name, without depending on any search service.

## Requirements

### Requirement: The directory lists public bodies

The system SHALL list confirmed public bodies alphabetically and paginated, excluding the practice public body, without depending on a search service.

#### Scenario: Directory with no query

- **WHEN** a visitor opens the public body directory
- **THEN** confirmed bodies are listed by name with no "search is unavailable" notice

#### Scenario: Unconfirmed and practice bodies

- **WHEN** an unconfirmed body or the practice body matches a query or filter
- **THEN** it is not listed

### Requirement: Public bodies can be found by name

The system SHALL return bodies for which every word of the query occurs in the name or alternative names, ignoring case and accents. Bodies whose name starts with the query SHALL come first.

#### Scenario: Words in any order

- **WHEN** a visitor searches for `council cork`
- **THEN** "Cork City Council" and "Cork County Council" are in the results

#### Scenario: Irish name without fadas

- **WHEN** a body has an alternative name containing "Áth" and a visitor searches for `ath`
- **THEN** the body is in the results

#### Scenario: Partial word

- **WHEN** a visitor types `financ` in the request wizard's body picker
- **THEN** "Department of Finance" is in the results

### Requirement: Public bodies can be filtered

The directory and the search API SHALL apply every filter they accept, alone or combined with a name query. Filtering by a category, classification or region SHALL include its descendants.

#### Scenario: API filter

- **WHEN** a client calls the public body search API with a jurisdiction and a query
- **THEN** only matching bodies in that jurisdiction are returned

### Requirement: Facet counts are provided

The directory and the search API SHALL return counts for their existing facets, computed over the bodies matching the query and the other active filters, in the existing response shape.

#### Scenario: Jurisdiction facet

- **WHEN** a client searches the API for a term matching bodies in two jurisdictions
- **THEN** the facets list both jurisdictions with the number of matching bodies in each
