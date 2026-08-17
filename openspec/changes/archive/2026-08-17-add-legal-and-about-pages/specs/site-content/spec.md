## Purpose

Defines the static informational pages served on the publicinformation.ie platform — the About page, Terms of Use, and Privacy Statement — including their canonical URLs, required content, and the footer navigation links that reach them.

## ADDED Requirements

### Requirement: About page is served at /about/
The system SHALL serve an About page at `https://foi.publicinformation.ie/about/` (URL path `/about/`) that returns HTTP 200 for unauthenticated visitors. The page SHALL state that the site is a web portal for viewing and submitting Freedom of Information requests, SHALL state that it is built on the open-source Froide platform, SHALL link to the Froide project, and SHALL state that the platform is managed by an individual, Dave Anderson, on a non-commercial and best-effort basis.

#### Scenario: About page loads for a visitor
- **WHEN** an unauthenticated client requests `/about/`
- **THEN** the response has HTTP status 200 and contains the text "Freedom of Information"

#### Scenario: About page names the platform and operator
- **WHEN** an unauthenticated client requests `/about/`
- **THEN** the response mentions the open-source Froide platform with a link to the Froide project, and states the platform is managed by Dave Anderson on a non-commercial, best-effort basis

### Requirement: Terms of Use page is served at /terms/
The system SHALL serve a Terms of Use page at URL path `/terms/` that returns HTTP 200 for unauthenticated visitors. The page SHALL present best-practice Terms of Use boilerplate appropriate for a non-commercial, best-effort FOI platform operated by an individual, including the conditions under which users may submit requests and the limitations of the operator's liability.

#### Scenario: Terms page loads for a visitor
- **WHEN** an unauthenticated client requests `/terms/`
- **THEN** the response has HTTP status 200 and contains "Terms of Use" as the page heading

#### Scenario: Terms page links from the signup form
- **WHEN** the signup terms checkbox is rendered
- **THEN** its "Terms and Conditions" link resolves to the `/terms/` page

### Requirement: Privacy Statement page is served at /privacy/
The system SHALL serve a Privacy Statement page at URL path `/privacy/` that returns HTTP 200 for unauthenticated visitors. The page SHALL present best-practice privacy policy content addressing the data the platform collects and publishes, including personal data in published FOI records, and SHALL reflect that the platform is operated by an individual on a non-commercial, best-effort basis.

#### Scenario: Privacy page loads for a visitor
- **WHEN** an unauthenticated client requests `/privacy/`
- **THEN** the response has HTTP status 200 and contains "Privacy" as the page heading

#### Scenario: Privacy page links from the signup form
- **WHEN** the signup terms checkbox is rendered
- **THEN** its "Privacy Statement" link resolves to the `/privacy/` page

### Requirement: Footer links reach the informational pages
The footer SHALL include visible links labelled "About", "Terms of Use", and "Privacy Statement" that resolve to `/about/`, `/terms/`, and `/privacy/` respectively. The footer SHALL NOT include a link labelled "Help" until a Help page exists. The footer MAY retain its existing "Report a problem with a record" link.

#### Scenario: Footer renders the three informational links
- **WHEN** any page renders the footer
- **THEN** the footer link list contains "About", "Terms of Use", and "Privacy Statement" in that order, and no "Help" link
