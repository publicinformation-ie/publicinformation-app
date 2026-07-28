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
sudo -u froide bash -c '
  cd /mnt/data/froide/app &&
  set -a && source .env && set +a &&
  exec .venv/bin/python manage.py seed_foi_requests \
    /mnt/data/froide/seed-data/foi-requests --dry-run
'
```

`DATABASE_URL` and the rest of the app config live in
`/mnt/data/froide/app/.env` (mode `0600`, owned by `froide` — see
`infra/ansible/roles/froide/tasks/main.yml` around the "Deploy .env" task).
Only the systemd units load it automatically via `EnvironmentFile=`; run
by hand, nothing sources it for you. Two failure modes to avoid:

- Sourcing `.env` in your own (root) shell and then `sudo -u froide python
  manage.py ...` does **not** work — `sudo` resets the environment for the
  target user by default, so the exported vars don't survive the switch.
  Source `.env` *inside* the `sudo -u froide bash -c '...'` subshell, as
  above, so export and execution happen in the same process.
- Without `DATABASE_URL` set at all, Django's `DatabaseURLValue` doesn't
  error — it silently falls back to its literal default
  `postgis://froide:froide@127.0.0.1:5432/froide`, which fails with
  `password authentication failed for user "froide"`. That error means the
  env wasn't loaded, not that the real password is wrong.

Fix everything the dry run reports before continuing. Expect it to reject:
ambiguous public body names, PDFs with no extractable text, missing files.

## Write run

```bash
sudo -u froide bash -c '
  cd /mnt/data/froide/app &&
  set -a && source .env && set +a &&
  exec .venv/bin/python manage.py seed_foi_requests \
    /mnt/data/froide/seed-data/foi-requests --confirm-reviewed
'
```

Add `--user someone@example.com` to either command to override the
manifest's `user_email` for that run. Record the request URLs it prints.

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
- [ ] **Pages are in the sitemap.** `curl -sS https://app.publicinformation.ie/sitemap.xml`
      then fetch the `foirequest` section and grep for a seeded slug.
- [ ] **The off-platform notice renders** on each seeded page, logged out.
- [ ] **The takedown link works** from both the footer and the notice.

## If something must come down

Set `visibility=1` on the `FoiRequest` in the admin (removes it from public
view), then request removal from Google Search Console. Do not delete the row
until the takedown report is resolved — you may need it.
