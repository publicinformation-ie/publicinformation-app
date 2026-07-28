# Publishing off-platform FOI responses to production

Phase 1: the maintainer's own already-answered requests. See
`docs/DEV_SEEDING.md` for the manifest format and `docs/superpowers/specs/2026-07-28-publish-foi-response-design.md`
for why it works this way.

## Before you start

- [ ] The takedown page is live at `https://app.publicinformation.ie/takedown/`
      and linked from the footer. **Nothing is published before this is true.**
- [ ] A dedicated publishing account exists — not the admin account, which the
      command refuses to use. Its display name and `private` setting are
      publicly visible on every request page it owns; decide both deliberately
      before seeding, because changing the display name later does not change
      pages already indexed.
- [ ] Every PDF has been redacted offline. Once a page is indexed it cannot be
      fully unpublished.
- [ ] ImageMagick is present on the host (page thumbnails). Check with
      `ansible prod -m shell -a 'convert -version'`. Missing means documents
      still get text and search, only previews are lost — not a blocker.

## Dry run

```bash
ssh prod
sudo -u froide /srv/froide/venv/bin/python /srv/froide/app/manage.py \
  seed_foi_requests /srv/froide/seed-data/ --dry-run
```

Fix everything it reports before continuing. Expect it to reject: ambiguous
public body names, PDFs with no extractable text, missing files.

## Write run

```bash
sudo -u froide /srv/froide/venv/bin/python /srv/froide/app/manage.py \
  seed_foi_requests /srv/froide/seed-data/ --confirm-reviewed
```

Record the request URLs it prints.

## Verify

- [ ] **The document queue drained.** Netdata's per-queue depth charts (see the
      `celery-queue-depth-monitoring-live` work) should return to zero. If they
      do not, check the worker is subscribed to the queue — a missing `-Q` has
      silently swallowed tasks on this host before.
- [ ] **Every document has text.** Extracted text lives on `Page.content`
      (`filingcabinet/models.py:549`), one row per page. In `manage.py shell`:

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
      `curl -sS -o /dev/null -w '%{http_code}\n' --resolve app.publicinformation.ie:443:<origin-ip> <url>`
      Use `--resolve` to bypass BunnyCDN and hit the origin, per the
      `phaseP-a-complete` notes.
- [ ] **Pages are indexable.** `curl -sS <url> | rg 'noindex'` returns nothing.
      `show.html` emits `noindex` when `not object.is_foi`, `object.same_as`, or
      `object.no_index` — the seeder sets `is_foi=True` and neither of the
      others, so this should be clean.
- [ ] **Pages are in the sitemap.** `curl -sS https://app.publicinformation.ie/sitemap.xml`
      then fetch the `foirequest` section and grep for a seeded slug.
- [ ] **The off-platform notice renders** on each seeded page, logged out.
- [ ] **The takedown link works** from both the footer and the notice.

## If something must come down

Set `visibility=1` on the `FoiRequest` in the admin (removes it from public
view), then request removal from Google Search Console. Do not delete the row
until the takedown report is resolved — you may need it.
