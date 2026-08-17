## Context

Froide already references `/about/`, `/terms/`, `/privacy/` via `FROIDE_CONFIG["content_urls"]` (froide/settings.py:634), and the signup terms checkbox links to `get_content_url("terms")` and `get_content_url("privacy")` (froide/account/forms.py:222). These paths currently 404. The site previously had footer links to all four pages but they were removed (952fc4cb2) because the pages didn't exist. `django.contrib.flatpages` is installed but no flatpage URL route is mounted in `froide/urls.py`, so DB-backed flatpages would require new routing plus DB records — more moving parts than needed.

See proposal.md — Why for motivation.

## Goals / Non-Goals

**Goals:**
- Serve three static, version-controlled HTML pages at the canonical Froide-referenced URLs.
- Restore footer navigation to the three pages.
- Keep the implementation aligned with the existing `takedown.html` + `TemplateView` pattern already used in `froide/urls.py`.

**Non-Goals:**
- No Help page, `/help/`, help nav templates, or Knowledge Base work.
- No DB-backed content management (no flatpage records, no admin editing).
- No changes to `content_urls` config — paths already match.

## Decisions

**Decision 1: Static templates over Django flatpages.**
Each page is a dedicated template (`froide/templates/about.html`, `terms.html`, `privacy.html`) wired via `TemplateView.as_view(template_name=...)`, mirroring the existing `takedown.html` route (froide/urls.py:112).
- Rationale: content is version-controlled and reviewable in git, deploys atomically with the app, no DB seeding, no admin dependency, and matches the project's "complexity is our enemy" constraint (docs/Goal.md). Editing content = editing a template, appropriate for a single-operator best-effort site.
- Alternative considered: Django flatpages (FlatPage records + mounting `django.contrib.flatpages.urls`). Rejected: adds DB records, a URL mount that doesn't exist yet, and admin editing for content that is essentially static boilerplate; more moving parts with no benefit here.

**Decision 2: Route placement in froide/urls.py.**
Add three `path()` entries alongside the existing `takedown/` TemplateView. Literal paths (`about/`, `terms/`, `privacy/`) placed in `froide_urlpatterns` so they don't collide with any dynamic segment routing. No `i18n` url pattern needed — `LANGUAGES` has only `en` active in this fork's prod config, and the existing content_urls paths are language-neutral.

**Decision 3: Footer links via `{% content_url %}`.**
Re-add the three links in `froide/templates/footer.html` using the `content_url` template tag (matching the design captured in docs/superpowers/plans/2026-07-21-homepage-redesign-part1-backend-and-chrome.md), leaving "Help" out. `{% content_url 'about' %}` etc. resolve through the existing `FROIDE_CONFIG["content_urls"]` map — no new config.

**Decision 4: Content approach.**
- About: original prose — what the site is, built on Froide (link to https://froide.org), managed by Dave Anderson, non-commercial best-effort.
- Terms of Use: standard best-practice boilerplate for a user-contributed FOI platform operated by an individual — acceptable use, user responsibilities (accuracy, lawfulness, no defamation), content licensing/ownership of submitted requests, takedown point of contact, liability disclaimer, no account guarantee.
- Privacy: GDPR-oriented best-practice boilerplate — data controller is the individual operator, what data is collected (account details, submitted FOI content), that submissions are published, email/contact data, cookies/session data, third parties (hosting provider, email provider, analytics if any), retention, data subject rights, contact email via existing `SITE_EMAIL` context processor.

**Decision 5: Test updates.**
Update `test_footer_grid_and_flat_menu` (froide/foirequest/tests/test_web.py:915) to expect `["About", "Terms of Use", "Privacy Statement"]`. Add a parameterized page test asserting 200 + content markers for the three URLs. Tests use the existing `client` fixture; no new fixtures needed.

## Risks / Trade-offs

- [Static content can't be edited at runtime] → Acceptable: content is low-churn boilerplate + one About page; edit-in-git is the intended workflow for this site.
- [Footer test asserts an exact link list; future Help page changes it again] → Mitigation: update the assertion in this change; the three links are stable.
- [Content boilerplate may need legal review] → Mitigation: drafted as best-practice boilerplate for an individual non-commercial operator; operator can revise templates in-place. Not a blocker for this session.
- [`content_urls` typo `privary` key exists upstream] → Fixed in this change: renamed to `privacy` in froide/settings.py so `get_content_url("privacy")` (used by the signup TermsForm, the proof form, and the footer link) resolves to `/privacy/` instead of falling back to `/`.

## Migration Plan

Deploy: templates + urls + footer + tests ship together in one commit. No data migration. No environment changes. After deploy, the signup form links and footer links resolve immediately.

Rollback: revert the commit — pages disappear and footer returns to current state. No data to un-migrate.

## Open Questions

None — decisions above cover the unknowns that would affect specs, approach, or tasks. Final legal wording of Terms/Privacy is a content-level detail that can be adjusted in the templates without changing the design.
