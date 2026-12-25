# Snaglist

Status checked against code on 2026-11-16.

- ✅ Language selector doesn't work - remove, from all pages (not just home)
  — navbar language link removed from `froide/templates/header.html` (`bbd44b24b`);
  the `language_select` block is now empty. (`hreflang` `<link>` tags in
  `foirequest/show.html` are metadata, not a selector.)
- Content
  - ✅ About — `/about/` (`79c5e369f`, `froide/templates/about.html`)
  - ✅ Terms of Use — `/terms/` (`79c5e369f`)
  - ✅ Privacy Statement — `/privacy/` (`79c5e369f`)
  - **OPEN:** Help — no Help page exists; footer deliberately omits the link until
    one does (`openspec/specs/site-content/spec.md`).
- Public bodies without email address — partly done: drafts can be saved for a
  body with no email (`c1e9f94ec`) and submitting to one is rejected with a JSON
  error instead of failing (`ae3a5c72d`).
  **OPEN:** the missing addresses themselves (data work in the
  `publicinformation-data` repo; 194/278 bodies had an email as of 2026-11-14).
- **OPEN:** Proof of identity - disable this — `froide.proof` is still in
  `INSTALLED_APPS`, routed at `account/proofs/`, and shown on the account
  settings page (`froide/account/templates/account/settings.html`).
- ✅ Propose change - lands at a 404 missing page — the change view only found
  bodies with an email address; it now finds every confirmed body, and the
  button is hidden on unconfirmed ones (2026-12-24). The form still requires
  an email address and website URL to submit.
