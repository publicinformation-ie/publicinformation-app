## 1. Shared Letter Preview

- [ ] 1.1 Create a reusable read-only letter preview representation using the existing law, user, body, signature, and full-text state.
- [ ] 1.2 Render standard template mode in sending order, distinguishing generated greeting/closing/signature sections from the author request text.
- [ ] 1.3 Render full-text mode without adding a second greeting or closing, while leaving the existing submitted body and `full_text` controls unchanged.
- [ ] 1.4 Handle differing multi-public-body templates with the existing generic fallback and appropriate explanatory context.

## 2. Wizard Integration

- [ ] 2.1 Integrate the shared preview into the writing step while preserving one named editable request-body field and its current validation behavior.
- [ ] 2.2 Integrate the same preview into the final review step and verify it updates after returning to edit and changing request or signature values.
- [ ] 2.3 Add concise translated guidance and accessible labels identifying the preview as read-only generated content and explaining what authors should omit from their body.
- [ ] 2.4 Verify the preview and editor layout remain usable and logically ordered at mobile and desktop breakpoints.

## 3. Verification

- [ ] 3.1 Add or update frontend/live coverage for standard template previews, generated-content distinction, and unchanged submitted request body.
- [ ] 3.2 Add coverage for full-text mode to ensure the preview does not duplicate template text and delivery semantics remain unchanged.
- [ ] 3.3 Add coverage for review-step consistency and the generic fallback when selected public bodies do not share one law template.
- [ ] 3.4 Run the relevant frontend lint/build checks and targeted request-wizard tests.
