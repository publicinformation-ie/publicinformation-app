## 1. About page

- [x] 1.1 Create `froide/templates/about.html` extending `base.html` (pattern: `takedown.html`): heading, lead describing the site as a portal for viewing and submitting FOI requests, section stating it is built on the open-source Froide platform with a link to https://froide.org, and a section stating the platform is managed by Dave Anderson on a non-commercial, best-effort basis
- [x] 1.2 Add `path("about/", TemplateView.as_view(template_name="about.html"), name="about")` to `froide/urls.py` `froide_urlpatterns` alongside the `takedown/` route

## 2. Terms of Use page

- [x] 2.1 Create `froide/templates/terms.html` extending `base.html`: best-practice Terms of Use boilerplate for an individual, non-commercial, best-effort FOI platform (acceptable use, user responsibilities for accuracy/lawfulness, publication of submitted requests, takedown point of contact, liability disclaimer)
- [x] 2.2 Add `path("terms/", TemplateView.as_view(template_name="terms.html"), name="terms")` to `froide/urls.py`

## 3. Privacy Statement page

- [x] 3.1 Create `froide/templates/privacy.html` extending `base.html`: GDPR-oriented best-practice privacy policy for a single-operator, non-commercial service (controller identity, data collected, publication of FOI content, contact email, retention, data subject rights)
- [x] 3.2 Add `path("privacy/", TemplateView.as_view(template_name="privacy.html"), name="privacy")` to `froide/urls.py`

## 4. Footer links

- [x] 4.1 In `froide/templates/footer.html`, re-add About / Terms of Use / Privacy Statement `<li>` links using `{% content_url %}` (Help excluded), keeping the `{% block footer_menu_custom %}` block

## 5. Tests

- [x] 5.1 Update `test_footer_grid_and_flat_menu` in `froide/foirequest/tests/test_web.py` to expect `["About", "Terms of Use", "Privacy Statement"]`
- [x] 5.2 Add a parameterized test asserting `/about/`, `/terms/`, `/privacy/` each return HTTP 200 and contain their content marker (e.g. "Freedom of Information" for about; "Terms of Use" heading; "Privacy" heading)

## 6. Verification

- [x] 6.1 Run `ruff check` on changed Python and `pytest froide/foirequest/tests/test_web.py` (with GDAL/GEOS/MAGICK env exports per AGENTS.md) and confirm all pass
- [x] 6.2 Manual smoke check in dev: `/about/`, `/terms/`, `/privacy/` render with site chrome; footer shows the three links; signup terms checkbox links resolve