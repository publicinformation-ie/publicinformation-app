## Why

The request wizard asks users to enter only the request-specific text, while Froide automatically adds the greeting, legal template text, closing, and signature around it. Although parts of this composition are currently shown, the full letter is not consistently visible while users write, making it easy to repeat generated text or misunderstand what will be sent.

## What Changes

- Show the complete composed letter in the request-writing step using the existing Froide law template and user-signature values.
- Clearly distinguish generated template content from the editable request-specific text.
- Keep the request body submitted and stored as user-entered content; the preview must not change `full_text` behavior or outbound message composition.
- Show the same composed-letter representation in the final review step, with the user-entered portion identifiable.
- Explain that greeting, closing, and signature content is added automatically and should not be typed into the request body.
- Preserve the existing server-side message construction and email envelope; this change does not add an exact outbound-email preview.

## Capabilities

### New Capabilities

- `request-wizard/full-letter-preview`: Present the complete generated FOI letter alongside the editable request text before submission.

### Modified Capabilities

None.

## Impact

- Frontend request wizard components under `frontend/javascript/components/makerequest/`.
- Existing Froide law and signature data already supplied to the Vue wizard.
- Request-wizard translations and frontend tests, including live request creation coverage.
- No database schema, API contract, request persistence, or server-side email-rendering changes are expected.
