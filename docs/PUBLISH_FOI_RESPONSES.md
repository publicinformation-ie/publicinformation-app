# Publishing off-platform FOI responses to production

Phase 1: the maintainer's own already-answered requests. See
`docs/DEV_SEEDING.md` for the two-step web UI (`/seed/`) and
`docs/superpowers/specs/2026-07-28-publish-foi-response-design.md`
(local-only, gitignored) for why it works this way. The `seed_foi_requests` management command and its
JSON manifest format were removed on 2026-07-29; the web UI is now the only
path, on production as everywhere else.

## Before you start

- [ ] The takedown page is live at `https://foi.publicinformation.ie/takedown/`
      and linked from the footer. **Nothing is published before this is true.**
- [ ] A dedicated publishing account exists with `is_trusted` set — not the
      admin/superuser account. This is convention, not enforced by the
      `/seed/` views (they only check `is_trusted`, an independent field a
      superuser account could also have set) — keeping the two separate is
      your responsibility. Its display name and `private` setting are
      publicly visible on every request page it owns; decide both
      deliberately before seeding, because changing the display name later
      does not change pages already indexed.
- [ ] Every PDF has been redacted offline. Once a page is indexed it cannot be
      fully unpublished.
- [ ] ImageMagick is present on the host (page thumbnails). Check with
      `ansible vps --vault-id default@.vault_pass -m shell -a 'convert -version'`
      (from `infra/ansible/`; the inventory group is `vps`, not `prod`). Missing means documents
      still get text and search, only previews are lost — not a blocker.

## Publish

Log in to `https://foi.publicinformation.ie/` as the trusted publishing
account, then use `/seed/new/` (step 1: title, public body, request date,
request text) followed by `/seed/<pk>/response/` (step 2: response date,
response text, outcome, PDFs, attestation checkbox). See `docs/DEV_SEEDING.md`
for the full flow and the requirements on uploaded files (PDF only, must have
selectable text). An unfinished step-1 draft is listed at `/seed/` for
resuming later.

## Verify

- [ ] **The document queue drained.** Netdata's per-queue depth charts (see the
      `celery-queue-depth-monitoring-live` work) should return to zero. If they
      do not, check the worker is subscribed to the queue — a missing `-Q` has
      silently swallowed tasks on this host before.
- [ ] **Every document has text.** Extracted text lives on `Page.content`
      (`filingcabinet/models.py:549`), one row per page. In `manage.py shell`
      (on prod, load `.env` first — see "One-off manage.py command" in
      `docs/PRODUCTION_DEPLOY.md`):

      ```python
      from froide.document.models import Document

      for d in Document.objects.filter(pending=False):
          chars = sum(len(p.content or "") for p in d.pages.all())
          print(d.pk, d.num_pages, chars, d.title)
      ```

      Any document with `chars == 0`, or with `num_pages == 0`, means a scanned
      PDF slipped past the pre-check or conversion failed — unpublish it and
      report the gap.
- [ ] **Pages are reachable logged out.** For each URL:
      `curl -sS -o /dev/null -w '%{http_code}\n' --resolve foi.publicinformation.ie:443:<origin-ip> <url>`
      Use `--resolve` to bypass BunnyCDN and hit the origin, per the
      `phaseP-a-complete` notes.
- [ ] **Purge Bunny's cache, then re-check every URL through the real CDN
      domain (no `--resolve`)** — including each non-PDF attachment's
      download link, not just the request page itself. The `--resolve` check
      above only proves the origin is correct; it says nothing about what
      Bunny has cached. A 2026-07-28 incident: a non-PDF (xlsx) attachment's
      download link hit an infinite redirect loop in production purely
      because Bunny had cached a stale 302 from earlier in the same seeding
      session, while the origin had returned the correct response the whole
      time — `--resolve` alone would have shown green and missed it.
      `curl -sS -o /dev/null -w '%{http_code}\n' -L <url>` (through the CDN)
      should end in `200` after at most one redirect.
- [ ] **Pages are indexable.** `curl -sS <url> | rg 'noindex'` returns nothing.
      `show.html` emits `noindex` when `not object.is_foi`, `object.same_as`, or
      `object.no_index` — the seeder sets `is_foi=True` and neither of the
      others, so this should be clean.
- [ ] **Pages are in the sitemap.** `curl -sS https://foi.publicinformation.ie/sitemap.xml`
      then fetch the `foirequest` section and grep for a seeded slug.
- [ ] **The off-platform notice renders** on each seeded page, logged out.
- [ ] **The takedown link works** from both the footer and the notice.

## If something must come down

Set `visibility=1` on the `FoiRequest` in the admin (removes it from public
view), then request removal from Google Search Console. Do not delete the row
until the takedown report is resolved — you may need it.
