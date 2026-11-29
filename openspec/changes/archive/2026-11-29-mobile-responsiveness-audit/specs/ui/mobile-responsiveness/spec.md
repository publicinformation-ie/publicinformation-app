# Spec Delta

## Purpose

Defines mobile usability behavior so that every login-free public page on publicinformation.ie is visible and usable on a mobile device.

## ADDED Requirements

### Requirement: Touch targets are large enough to tap on mobile
The system SHALL ensure interactive elements (buttons, links, form controls) on public pages have sufficient size and spacing to be tapped reliably on a mobile device, per Lighthouse's `target-size` mobile audit.

#### Scenario: Public page passes mobile touch-target audit
- **WHEN** a Lighthouse mobile-preset audit runs on a login-free public page
- **THEN** the `target-size` audit score is 1 (pass)

### Requirement: Images reserve their display space before loading
The system SHALL give every `` element explicit `width` and `height` attributes so the browser reserves layout space and avoids content shift as images load on mobile.

#### Scenario: Page passes mobile unsized-images audit
- **WHEN** a Lighthouse mobile-preset audit runs on a login-free public page
- **THEN** the `unsized-images` audit score is 1 (pass)

### Requirement: Visible labels match accessible names
The system SHALL ensure the visible text of interactive elements matches their accessible name, so mobile screen readers and voice control announce the same label a user sees.

#### Scenario: Public page passes mobile label-name audit
- **WHEN** a Lighthouse mobile-preset audit runs on a login-free public page
- **THEN** the `label-content-name-mismatch` audit reports no failures: score 1, or not applicable when no element combines visible text with a programmatic accessible name

### Requirement: Pages do not shift layout unexpectedly on mobile
The system SHALL keep cumulative layout shift low on public pages so content does not jump around while a user is reading or tapping on a mobile device.

#### Scenario: Account new page stays within mobile CLS threshold
- **WHEN** a Lighthouse mobile-preset audit runs on `/account/new/`
- **THEN** the `cumulative-layout-shift` score is below 0.25 (good)

### Requirement: Public pages remain usable on a mobile viewport
The system SHALL serve every login-free public page so that it is readable and operable without horizontal scrolling or pinch-zooming on a mobile device.

#### Scenario: Mobile viewport meta tag is valid
- **WHEN** a Lighthouse mobile-preset audit runs on a login-free public page
- **THEN** the `meta-viewport` audit score is 1 (pass)
