## Purpose

Defines mobile usability behavior so that every login-free public page on publicinformation.ie, and every page reachable after login, is visible and usable on a mobile device.

## Requirements

### Requirement: Touch targets are large enough to tap on mobile
The system SHALL ensure interactive elements (buttons, links, form controls) on public pages, including pages only reachable after login, have sufficient size and spacing to be tapped reliably on a mobile device, per Lighthouse's `target-size` mobile audit.

#### Scenario: Public page passes mobile touch-target audit
- **WHEN** a Lighthouse mobile-preset audit runs on a login-free public page
- **THEN** the `target-size` audit score is 1 (pass)

#### Scenario: Logged-in page passes mobile touch-target audit
- **WHEN** a Lighthouse mobile-preset audit runs on a page reachable only after login
- **THEN** the `target-size` audit score is 1 (pass)

### Requirement: Images reserve their display space before loading
The system SHALL give every `<img>` element explicit `width` and `height` attributes on public and authenticated pages, so the browser reserves layout space and avoids content shift as images load on mobile.

#### Scenario: Page passes mobile unsized-images audit
- **WHEN** a Lighthouse mobile-preset audit runs on a login-free public page
- **THEN** the `unsized-images` audit score is 1 (pass)

#### Scenario: Logged-in page passes mobile unsized-images audit
- **WHEN** a Lighthouse mobile-preset audit runs on a page reachable only after login
- **THEN** the `unsized-images` audit score is 1 (pass)

### Requirement: Visible labels match accessible names
The system SHALL ensure the visible text of interactive elements on public and authenticated pages matches their accessible name, so mobile screen readers and voice control announce the same label a user sees.

#### Scenario: Public page passes mobile label-name audit
- **WHEN** a Lighthouse mobile-preset audit runs on a login-free public page
- **THEN** the `label-content-name-mismatch` audit reports no failures: score 1, or not applicable when no element combines visible text with a programmatic accessible name

#### Scenario: Logged-in page passes mobile label-name audit
- **WHEN** a Lighthouse mobile-preset audit runs on a page reachable only after login
- **THEN** the `label-content-name-mismatch` audit reports no failures: score 1, or not applicable when no element combines visible text with a programmatic accessible name

### Requirement: Pages do not shift layout unexpectedly on mobile
The system SHALL keep cumulative layout shift low on public and authenticated pages so content does not jump around while a user is reading or tapping on a mobile device.

#### Scenario: Account new page stays within mobile CLS threshold
- **WHEN** a Lighthouse mobile-preset audit runs on `/account/new/`
- **THEN** the `cumulative-layout-shift` score is below 0.25 (good)

#### Scenario: Logged-in page stays within mobile CLS threshold
- **WHEN** a Lighthouse mobile-preset audit runs on a page reachable only after login
- **THEN** the `cumulative-layout-shift` score is below 0.25 (good)

### Requirement: Public pages remain usable on a mobile viewport
The system SHALL serve every login-free public page and every page reachable after login so that it is readable and operable without horizontal scrolling or pinch-zooming on a mobile device.

#### Scenario: Mobile viewport meta tag is valid
- **WHEN** a Lighthouse mobile-preset audit runs on a login-free public page
- **THEN** the `meta-viewport` audit score is 1 (pass)

#### Scenario: Logged-in page does not scroll horizontally
- **WHEN** a page reachable only after login is rendered at 320, 360 and 412 CSS pixels wide
- **THEN** the document scroll width equals its client width at each of those widths

### Requirement: Logged-in pages expose no serious accessibility violations
The system SHALL keep authenticated pages free of serious and critical accessibility violations, so the logged-in surface does not regress after it has been audited.

#### Scenario: Automated accessibility check covers logged-in pages
- **WHEN** the automated accessibility suite checks a logged-in page as a signed-in user
- **THEN** the page has no violation of serious or critical impact
