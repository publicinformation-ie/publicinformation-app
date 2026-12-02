# foi/delivery-status Specification

## Purpose
Restores per-message outbound delivery state for FOI mail sent through a
transactional email provider, so request pages show whether a message was
delivered, is still pending, or bounced.

## Requirements

### Requirement: Provider message id is captured at send time

When tracking is enabled and the mail provider accepts an outbound FOI message,
the system SHALL record the provider's message id against that `FoiMessage`. The
provider id SHALL be the identifier the provider returns for that accepted send,
not an id inferred from recipient, subject, or timing.

#### Scenario: Provider returns a queue id

- **WHEN** tracking is enabled, the provider accepts an outbound message, and it returns an identifier for the send
- **THEN** the system stores that identifier in a record linked one-to-one with the sent `FoiMessage`

#### Scenario: Provider response has no usable id

- **WHEN** a message is accepted but the provider returns no usable identifier
- **THEN** the send still succeeds, no provider id is stored, and the message remains in the pending state without raising to the requester

#### Scenario: Tracking disabled

- **WHEN** tracking is not enabled and a message is sent
- **THEN** no provider id is recorded and the existing send behaviour is unchanged

### Requirement: Provider state is polled for unfinished messages

The system SHALL periodically fetch delivery state from the provider for
messages that have a recorded provider id and do not yet have a final delivery
status, including tracked messages older than the primary lookback window.
Polling SHALL NOT prevent or delay the original send.

#### Scenario: Delivered message

- **WHEN** the provider reports the message accepted by the recipient server
- **THEN** the system records the delivery status as sent

#### Scenario: Hard bounce

- **WHEN** the provider reports the message permanently rejected or the mailbox missing
- **THEN** the system records the delivery status as bounced

#### Scenario: Temporary rejection

- **WHEN** the provider reports the message temporarily rejected and still retrying
- **THEN** the system records the delivery status as deferred

#### Scenario: Older message still pending

- **WHEN** a tracked message is older than the recent-listing window and still has no final status
- **THEN** the system still checks it through a bounded provider lookup

#### Scenario: Final state already reached

- **WHEN** a message already has a final delivery status
- **THEN** subsequent polls do not change it and do not trigger duplicate side effects

#### Scenario: Send is independent of polling

- **WHEN** the poller is disabled, has never run, or its last run failed
- **THEN** an outbound message is still sent normally

### Requirement: Provider states reuse the existing delivery status model

The system SHALL express provider outcomes using the existing
`DeliveryStatus` values and the existing delivery-recording path, so that
templates, requester confirmations, and bounce problem reports behave as they
do for Postfix-derived statuses.

#### Scenario: Delivered status reaches the request page

- **WHEN** a message's provider state is recorded as delivered
- **THEN** the request page shows the message as sent successfully

#### Scenario: Bounced status reaches the request page

- **WHEN** a message's provider state is recorded as bounced
- **THEN** the request page shows that delivery failed and the technical log is available to users who can read the request

#### Scenario: Requester confirmation is not duplicated

- **WHEN** the same delivered state is observed on more than one poll
- **THEN** the requester receives at most one "message was sent" confirmation

### Requirement: Hard bounces create a problem report

When a provider hard bounce is recorded for a message, the system SHALL create a
`BOUNCE_PUBLICBODY` problem report once, using the provider's diagnostic text as
the description.

#### Scenario: First hard bounce

- **WHEN** a tracked message first transitions to bounced
- **THEN** exactly one `BOUNCE_PUBLICBODY` problem report is created for that message

#### Scenario: Repeated observation of the same bounce

- **WHEN** polling observes the same bounced state again
- **THEN** no additional problem report is created

### Requirement: Provider policy failures do not create a bounce report

When a provider failure is not a hard bounce — for example a blocklist, spam
classification, or cancellation — the system SHALL record a failed delivery
status without creating a `BOUNCE_PUBLICBODY` problem report.

#### Scenario: Blocklisted message

- **WHEN** the provider reports a message as blocked or cancelled rather than rejected by the recipient server
- **THEN** the delivery status is failed and no public-body bounce report is created

### Requirement: Tracking is configurable and fails safe

Delivery tracking SHALL be disabled by default and enabled by deployment
configuration. When disabled, or when the provider API is unavailable, sending
and other site behaviour SHALL continue unchanged.

#### Scenario: Tracking disabled

- **WHEN** delivery tracking is not enabled in settings
- **THEN** messages are still sent and no provider polling occurs

#### Scenario: Provider API unavailable

- **WHEN** a poll fails because the provider API is unreachable or returns an error
- **THEN** the task logs the failure, leaves existing statuses unchanged, and retries on the next interval

### Requirement: Provider credentials and message content are not exposed

The system SHALL authenticate to the provider using the existing outbound mail
credentials and SHALL NOT log credentials or full message bodies. Provider
diagnostics stored in the delivery log SHALL be limited to SMTP response lines
and SHALL remain visible only to users who can read the request.

#### Scenario: Provider request fails with an auth error

- **WHEN** the provider rejects the credentials
- **THEN** the failure is logged without the secret value and tracking resumes only after credentials are fixed

#### Scenario: Delivery log is displayed

- **WHEN** a user who can read the request expands the delivery log
- **THEN** they see provider diagnostic text but no credentials and no message body
