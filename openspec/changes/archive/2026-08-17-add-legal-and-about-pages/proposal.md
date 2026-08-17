## Why

The site links to About, Terms of Use, and Privacy Statement pages in its signup form and its intended footer design, but no such pages exist — all three currently return 404. Froide's `content_urls` config already maps `about`, `terms`, and `privacy` to `/about/`, `/terms/`, `/privacy/` (froide/settings.py:634), and a past commit stripped the corresponding footer links precisely because the pages were missing (952fc4cb2).

## What Changes

- Add three static, version-controlled Django template pages served at the URLs Froide already references:
  - `/about/` — describes what the site is (viewing and submitting Freedom of Information requests), states it is built on the open-source Froide platform (with a link to https://froide.org or the project's GitHub), and states the platform is managed by an individual, Dave Anderson, on a non-commercial, best-effort basis.
  - `/terms/` — Terms of Use using best-practice boilerplate, tailored to a non-commercial, best-effort FOI platform operated by an individual.
  - `/privacy/` — Privacy Policy using best-practice boilerplate (GDPR-oriented), tailored to a single-operator, non-commercial service.
- Restore the About / Terms of Use / Privacy Statement links to the footer (`froide/templates/footer.html`), leaving Help out (out of scope).
- Update `test_footer_grid_and_flat_menu` in `froide/foirequest/tests/test_web.py` so the expected footer link list drops Help (currently asserts `["About", "Terms of Use", "Privacy Statement", "Help"]`, which is failing against the live footer).
- Add a test asserting each of the three pages returns 200 and contains expected content markers.

## Capabilities

### New Capabilities
- `site-content`: static informational pages served on the site — the About page, Terms of Use, and Privacy Statement, the canonical URL for each, and the footer links that reach them.

### Modified Capabilities
<!-- None — existing spec `infra/production-domain` is unrelated to these pages. -->

## Impact

- **Templates (new)**: `froide/templates/about.html`, `froide/templates/terms.html`, `froide/templates/privacy.html` — extending `base.html`, following the existing `takedown.html` pattern.
- **URLs**: three `TemplateView` routes in `froide/urls.py` — `/about/`, `/terms/`, `/privacy/` — matching `content_urls` so the signup form and account forms' existing links resolve.
- **Footer**: `froide/templates/footer.html` re-adds the three links using `{% content_url %}`.
- **Tests**: `froide/foirequest/tests/test_web.py` — update the footer menu assertion; add page-content tests.
- **Out of scope**: Help page, `/help/`, the help navigation templates, and the Knowledge Base.
