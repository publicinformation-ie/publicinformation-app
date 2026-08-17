## Purpose

Help request authors understand the boundary between their request-specific text and the letter content Froide adds automatically before submission.

## ADDED Requirements

### Requirement: Show the composed letter while writing

The request wizard SHALL show a read-only representation of the complete composed letter alongside the editable request-specific body before submission.

#### Scenario: Standard template mode

- **WHEN** the author is editing a request with normal template wrapping enabled
- **THEN** the composed representation shows the applicable greeting, the author's request text, the applicable closing, and the current signature value in their sending order

#### Scenario: The author edits the request text

- **WHEN** the author changes the subject, request body, or available signature details
- **THEN** the composed representation updates without changing the value or meaning of the editable request body field

#### Scenario: A single applicable template is unavailable

- **WHEN** the selected public bodies do not share one applicable letter template
- **THEN** the wizard shows its existing generic/fallback letter representation and does not present it as an exact public-body-specific message

### Requirement: Distinguish generated and author content

The wizard SHALL make it clear which portions of the composed representation are generated template content and which portion is the author's editable request text.

#### Scenario: Author views the writing step

- **WHEN** the composed letter is displayed beside the editor
- **THEN** the author can identify the generated greeting, closing, and signature separately from the request-specific text

#### Scenario: Author receives writing guidance

- **WHEN** the author views the request body editor or its composed representation
- **THEN** the wizard explains that generated greeting, closing, and signature content should not be repeated in the request body

### Requirement: Preserve full-text semantics

The preview SHALL reflect the existing full-text option without changing how the request body is submitted, stored, or wrapped for delivery.

#### Scenario: Full-text mode is enabled

- **WHEN** the author chooses not to wrap the body in Froide's template
- **THEN** the composed representation shows the entered full text without adding a second greeting or closing, and submission retains the existing full-text behavior

#### Scenario: Preview is displayed before submission

- **WHEN** the author views either the writing step or final review
- **THEN** the preview does not create, persist, or submit a second composed-body value

### Requirement: Keep writing and final review consistent

The final review step SHALL show the same composed-letter content and generated-versus-author distinction as the writing step.

#### Scenario: Author reaches final review

- **WHEN** the author advances to the review-and-submit step
- **THEN** the complete composed letter is visible without requiring the author to return to the editor

#### Scenario: Author changes the request from review

- **WHEN** the author returns to the writing step, changes the request, and revisits review
- **THEN** the review reflects the updated composed letter and does not show stale template or signature content
