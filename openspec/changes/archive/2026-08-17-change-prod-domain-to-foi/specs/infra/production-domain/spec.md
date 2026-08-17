## Purpose

Defines the production serving domain for the publicinformation.ie platform: `foi.publicinformation.ie` is the single canonical hostname, and the former `app.publicinformation.ie` is fully retired.

## ADDED Requirements

### Requirement: Canonical production hostname is foi.publicinformation.ie
The system SHALL use `https://foi.publicinformation.ie` as its canonical production site URL. Django's `SITE_URL` and `ALLOWED_HOSTS` SHALL be set to `foi.publicinformation.ie` and MUST NOT include `app.publicinformation.ie`.

#### Scenario: Site URL is canonical
- **WHEN** the production Django configuration is rendered
- **THEN** `DJANGO_SITE_URL` is `https://foi.publicinformation.ie` and `DJANGO_ALLOWED_HOSTS` contains exactly `foi.publicinformation.ie` (no `app.publicinformation.ie`)

### Requirement: foi.publicinformation.ie serves the production site
The system SHALL serve the site over HTTPS for `foi.publicinformation.ie`, including the plain-HTTP origin-pull channel used by the CDN, static files, public filingcabinet documents, and protected media via the permission-checked X-Accel path. A request to `foi.publicinformation.ie` with an unauthenticated path SHALL return HTTP 200, and a direct request to `/protected/*` SHALL be refused (HTTP 403/404).

#### Scenario: Homepage responds over HTTPS
- **WHEN** a client requests `https://foi.publicinformation.ie/`
- **THEN** the response has HTTP status 200

#### Scenario: Direct protected media request is refused
- **WHEN** a client directly requests `https://foi.publicinformation.ie/protected/foi/does-not-matter.pdf`
- **THEN** the response has HTTP status 403 or 404, and no file is served

#### Scenario: CDN origin pull is served on port 80
- **WHEN** the CDN edge pulls the origin at `http://foi.publicinformation.ie:80/`
- **THEN** the response has HTTP status 200 and is NOT an HTTP-to-HTTPS redirect

### Requirement: app.publicinformation.ie is decommissioned
The system SHALL no longer resolve or serve `app.publicinformation.ie`. Its DNS record SHALL be removed, its Caddy vhost SHALL be removed, and its CDN pullzone SHALL be retired. No production configuration, smoke test, acceptance check, or runbook documentation SHALL reference `app.publicinformation.ie`.

#### Scenario: Old hostname no longer resolves
- **WHEN** a DNS query is made for `app.publicinformation.ie`
- **THEN** no DNS record is returned

#### Scenario: Old hostname is not served
- **WHEN** a request is made to `app.publicinformation.ie`
- **THEN** the site is not served under that hostname

#### Scenario: No repository references remain
- **WHEN** the repository is searched for `app.publicinformation.ie`
- **THEN** no matches are found in production configuration, playbooks, smoke tests, or runbook documentation