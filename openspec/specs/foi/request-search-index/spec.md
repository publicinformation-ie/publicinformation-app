# foi/request-search-index Specification

## Purpose
Defines which FOI request content the app publishes to the shared search service, and guarantees that the copy stays current and is withdrawn when a request stops being public.

## Requirements

### Requirement: Only published content is indexed

The system SHALL publish a request to the search service only while it is listable as defined by `foi/request-search`. The published text SHALL contain only content an anonymous visitor can read on the request page.

#### Scenario: Private request

- **WHEN** a non-public request is created or changed
- **THEN** nothing about it is sent to the search service

#### Scenario: Redacted and hidden content

- **WHEN** a public request has redacted text, a hidden message, a draft and an unapproved attachment
- **THEN** the published text has the redacted version and omits the hidden message, the draft and the attachment's name

### Requirement: Changes reach the index promptly

The system SHALL publish a new or changed public request, including new messages, within 15 minutes while the search service is available.

#### Scenario: New reply

- **WHEN** a reply is added to a public request
- **THEN** the request can be found by a word in the reply within 15 minutes

### Requirement: Withdrawn requests are removed

When a request is deleted or stops being listable, the system SHALL remove it from the search service, retrying until the service accepts the removal or the nightly reconciliation removes it.

#### Scenario: Request made private

- **WHEN** a public request is made non-public
- **THEN** its record is removed from the search service

#### Scenario: Service down during removal

- **WHEN** the search service is unavailable at the time a request is made non-public
- **THEN** the removal is retried, and is completed at the latest by the next successful reconciliation

### Requirement: The index is reconciled nightly

The system SHALL replace the whole published set every night with the current listable requests, and SHALL allow an operator to do so on demand. A failed replacement SHALL leave the previous set in place.

#### Scenario: Missed update

- **WHEN** a change was never published because of a fault
- **THEN** the next successful nightly run corrects it

#### Scenario: No listable requests left

- **WHEN** the nightly run finds that no request is listable but records of non-public requests are still indexed
- **THEN** those records are removed

#### Scenario: Replacement fails part-way

- **WHEN** the search service fails or rejects a record during a replacement
- **THEN** the previous records stay searchable and the failure is logged as an error

#### Scenario: Change during a replacement

- **WHEN** a request changes while a replacement is running
- **THEN** the change is present in the index after the replacement ends

### Requirement: Indexing never blocks FOI work

Failure or slowness of the search service SHALL NOT prevent or delay saving a request, sending a message or receiving mail.

#### Scenario: Reply arrives while the service is down

- **WHEN** inbound mail is processed while the search service is unreachable
- **THEN** the message is stored and shown on the request as normal

#### Scenario: Indexing not configured

- **WHEN** no indexing credentials are configured
- **THEN** no calls are made to the search service and no errors are logged

### Requirement: Service credentials stay on the server

The system SHALL use separate credentials for reading and indexing, limited to the app's own scope, and SHALL NOT expose either to browsers or logs.

#### Scenario: Credential scope

- **WHEN** either app credential is used against another producer's scope
- **THEN** the search service refuses it
