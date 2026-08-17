## Context

The request wizard already receives the selected law, user details, request body, and `full_text` state in the frontend. It currently derives greeting, closing, and signature text from those values, while the server later constructs the outbound message and adds the email envelope. See `proposal.md` and `specs/request-wizard/full-letter-preview/spec.md` for the motivation and behavior contract.

The preview must remain presentation-only. The submitted `body` is the request-specific content, and `full_text` controls whether Froide wraps that content when creating the outbound message.

## Goals / Non-Goals

**Goals:**

- Make the complete letter visible during writing and final review.
- Reuse the existing law, user, and full-text state rather than introducing a preview API.
- Keep generated content visually distinct from the author-controlled request text.
- Ensure the writing and review representations cannot drift apart.
- Keep the layout usable on mobile and desktop.

**Non-Goals:**

- Previewing the exact final email envelope, request number, secret reply address, upload URL, postal address, or footer.
- Changing server-side message construction, request persistence, drafts, or the `full_text` contract.
- Adding a new law/template data model or external dependency.

## Decisions

### Reuse client-side composition for the letter preview

The preview will use the existing frontend letter composition values for the greeting, closing, signature, selected law, body, and `full_text` state. This keeps the change local to the wizard and avoids a request-preview endpoint that would need fabricated request identifiers and secret addresses.

**Alternative considered:** Render the complete outbound email on the server using `construct_initial_message_body`. Rejected because the email template requires persisted request-specific values that do not exist before submission, and because the requested behavior concerns the letter template rather than the email envelope.

### Share one read-only letter representation between writing and review

The composed-letter markup should be factored into a small reusable frontend presentation component or equivalent shared rendering path. The writing step will retain a separate editable body control; the preview must not become the submitted body field. The review step will consume the same representation so its ordering, spacing, full-text behavior, and generated-content styling remain consistent.

**Alternative considered:** Independently extend the existing markup in `request-form.vue` and `review-request.vue`. Rejected because the two views could diverge when law selection, signatures, or full-text behavior changes.

### Treat differing templates as an approximate preview

When multiple selected public bodies do not resolve to one common law, the existing generic fallback representation will be used. The UI will retain or extend the existing warning context rather than pretending that one preview is exact for every recipient. Single-public-body or common-law selections will use the applicable law text.

### Mark generated content without duplicating it into the body

Generated greeting, closing, and signature sections will be styled and labelled as generated/read-only content, while the author's request text will be highlighted as the editable portion. Guidance will be provided near the editor or preview. No generated text will be copied into the submitted body in normal template mode.

### Preserve full-text behavior explicitly

When full-text mode is enabled, the preview will show the entered body as the complete author-controlled letter according to existing behavior, without adding another greeting or closing. The implementation must not use the preview value as a replacement for the existing form field or alter the hidden `full_text` input.

## Risks / Trade-offs

- **[Risk]** The client-side preview can differ from the final server-rendered email envelope. **Mitigation:** Scope and label it as a letter preview, reuse existing law/signature values, and explicitly exclude envelope content from this change.
- **[Risk]** A multi-public-body request may have different laws or letter templates. **Mitigation:** Use the existing fallback representation and warning; do not claim the preview is exact for every recipient in that case.
- **[Risk]** Duplicating the request body in an editor and preview could confuse assistive-technology users. **Mitigation:** Give the preview an explicit read-only label, preserve a single named editable body field, and verify keyboard and screen-reader-friendly ordering.
- **[Risk]** Authors may still paste greeting or closing text into their request. **Mitigation:** Keep Froide's existing duplicate-greeting/closing warnings and add concise instructional copy near the composed letter.
