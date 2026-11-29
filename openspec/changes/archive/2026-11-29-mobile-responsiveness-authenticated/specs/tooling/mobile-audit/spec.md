# Spec Delta

## Purpose

Defines how the mobile audit harness covers pages behind a login, and the safety guarantees that let it exercise logged-in actions — including request creation — without any mail reaching an external recipient.

## ADDED Requirements

### Requirement: Audit harness can audit authenticated routes
The mobile audit harness SHALL support an opt-in authenticated run that authenticates as a dedicated local user and audits logged-in pages with the same mobile preset and report format as public pages, leaving the default run unauthenticated.

#### Scenario: Authenticated run audits logged-in pages
- **GIVEN** a local server and a seeded audit user
- **WHEN** the harness runs in authenticated mode
- **THEN** each configured logged-in route is audited with the mobile preset and a report is written for it

#### Scenario: Default run stays unauthenticated
- **WHEN** the harness runs with no credentials configured
- **THEN** it audits the public route list only and needs no login

#### Scenario: Incomplete credentials fail loudly
- **WHEN** authenticated mode is requested without a usable username and password
- **THEN** the run exits non-zero before auditing any route, naming what is missing

### Requirement: Audit runs never deliver mail outside the machine
The harness SHALL run against a server whose outbound mail cannot reach an external recipient, and SHALL confirm that no external delivery happened before reporting success.

#### Scenario: Mailed actions stay local
- **WHEN** an audit exercises an action that sends mail
- **THEN** each message is dropped by the outbound sandbox gate or written to a local file backend, and none is delivered to an external recipient

#### Scenario: Run reports the outbound-mail check
- **WHEN** an authenticated run finishes
- **THEN** it reports whether external delivery was possible, and fails the run when it was

#### Scenario: Unsafe environment is refused
- **WHEN** the target server has real outbound FOI sending enabled, or general mail pointed at a remote backend
- **THEN** the authenticated run refuses to start and says which condition is unsafe

### Requirement: Audit submissions address only simulated public bodies
The harness SHALL submit request-creating actions only to the seeded practice authority, so no request object produced by an audit names a real Irish public body.

#### Scenario: Wizard submission targets the practice authority
- **WHEN** an audit submits a request through the make-request wizard
- **THEN** the request's public body is the practice authority and the request is not public
