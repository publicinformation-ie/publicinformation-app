# Syncing with upstream Froide

This fork has no upstream link by default — GitHub `origin` (was Codeberg until 2026-12-01) is a plain copy
of Froide at fork time, not a tracked fork. Without a deliberate sync
procedure, upstream security patches and bugfixes never reach this repo.
This is the runbook for pulling them in. It implements the design in
`docs/UPSTREAM_ALIGNMENT.md` (see section "Sync workflow").

## Remote setup (already done)

```bash
git remote add upstream https://github.com/okfde/froide.git
git remote set-url --push upstream no_push
```

`no_push` is not a git keyword — it's an invalid URL. An accidental
`git push upstream` fails at transport resolution, so the fetch-only
constraint doesn't depend on anyone remembering not to push.

## Prerequisites

The gates below need the dev environment up:

- venv active with `GDAL_LIBRARY_PATH` / `GEOS_LIBRARY_PATH` / `MAGICK_HOME`
  exported (see `docs/DEV_SETUP.md`)
- `docker compose -f compose-dev.yaml up -d` (Postgres+PostGIS, Elasticsearch)

## Pre-check

Before creating a sync branch, check whether the merge is even textually
clean:

```bash
git merge-tree --write-tree main upstream/main
```

Exit 0 means a clean textual merge. This is not the whole story: this fork's
divergence from upstream is concentrated in `frontend/styles/` SCSS and
`froide/templates/`, and upstream `.vue` changes can merge cleanly while
still needing a visual check of the affected pages — the SCSS is what
actually renders those components, and git's conflict detection has no
opinion on rendered output.

## Runbook

1. `git fetch upstream`
2. `git switch -c sync/upstream-$(date +%F) main`
3. `git merge upstream/main` — resolve any conflicts on this branch, never
   on `main`
4. `make test` — ruff + pytest
5. `pnpm run build` — catches SCSS and manifest breakage
6. `python manage.py migrate --check` — flags new upstream migrations
7. `git switch main`
8. `git merge --no-ff sync/upstream-YYYY-MM-DD`

Step 8 is `--no-ff` deliberately. `main` is published to GitHub and is the
production deploy source (`froide_git_repo` in
`infra/ansible/group_vars/all/vars.yml`, checked out at `froide_git_ref`,
default `main`, by `infra/ansible/roles/froide/tasks/main.yml`), so the sync must land as a
single identifiable merge commit — never a rebase, which would rewrite
history already relied on for deploys.

## Rules that exist because they fail silently

- **Never resolve a conflict with a blanket `--ours`.** Discarding
  upstream's side hides the change rather than rejecting it, and the same
  conflict then recurs on every later sync — you pay the cost repeatedly
  instead of once.
- **New upstream migrations are the real risk, not templates.** Run
  `python manage.py migrate --check` before merging to `main`; production
  applies migrations on deploy, so an unreviewed migration reaches prod
  automatically.
- **Verify the ref you are comparing against.** Run
  `git ls-remote https://github.com/okfde/froide.git refs/heads/main` and
  compare it to `git rev-parse upstream/main`. During the 2026-07-25
  session a stale `.git/FETCH_HEAD`, left over from an `origin` fetch, made
  this fork's own 143 commits look like incoming upstream work — complete
  with a phantom migration that did not exist upstream.

## Fork changes to upstream files (ongoing)

Changes in this section live in files shared with upstream Froide; keep them
small and re-apply them on syncs (see the sync runbook above).
The `restore-app-search` work (2026-12-22) touches:

- `froide/settings.py`: `django.contrib.postgres` in `INSTALLED_APPS`;
  `froide.search_gateway` app; `SEARCH_GATEWAY_*` settings;
  `FROIDE_SEARCH_ENABLED` env-backed (`DJANGO_FROIDE_SEARCH_ENABLED`);
  `froide.search_gateway.tasks.*` Celery route; nightly beat entry in
  `Production`.
- `froide/helper/search/views.py`: `database_filterset` no-Elasticsearch path,
  database pagination/facets, gateway-unavailable handling.
- `froide/helper/search/paginator.py`: `DatabasePaginator`.
- `froide/helper/templates/helper/search/search_base.html`: optional browse-all
  link in the unavailable notice.
- `froide/foirequest/filters.py` (`FoiRequestDatabaseFilterSet`),
  `froide/foirequest/views/list_requests.py` (database path, gateway query,
  highlight, feed 503), `froide/foirequest/api_views/request.py`
  (`database_search_view`), `froide/foirequest/views/make_request.py`
  (`searchUnavailable` i18n key).
- `froide/publicbody/filters.py` (`PublicBodyDatabaseFilterSet`,
  `PublicBodyAPIDatabaseFilterSet`), `froide/publicbody/views.py`
  (`PublicBodySearch` database mode), `froide/publicbody/api_views.py`
  (`database_search_view` with filters/facets).
- `froide/publicbody/migrations/0056_enable_unaccent.py`.
- `frontend/javascript/components/makerequest/similar-request-search.vue`
  (503 unavailable message) and
  `frontend/javascript/components/publicbody/publicbody-beta-chooser.vue`
  and `pb-filter.vue` (empty geo-region fixture guard so the body picker loads
  with Irish config).
- Updated tests: `froide/helper/tests/test_search_disabled.py`,
  `froide/search_gateway/tests/` (fork-only new tests).

Fork-only modules added: `froide/foirequest/querysets.py`,
`froide/helper/search/database.py`, `froide/publicbody/querysets.py`,
`froide/search_gateway/` (except its `signals.py` is app-local; no upstream
edits). Docs updated: `docs/INTEGRATION.md`, `docs/PRODUCTION_DEPLOY.md`,
`docs/DEV_SETUP.md`, `docs/UPSTREAM_SYNC.md`, `docs/STATUS.md`;
`infra/ansible` and `openspec/changes/restore-app-search/` are fork-only.

## Cadence

Monthly, plus ad hoc before starting significant feature work — it's
cheaper to absorb upstream before building on top of it than to untangle
the two afterwards.

## Sync log

### 2026-12-02 (branch `sync/upstream-2026-12-02`, upstream `fc36819e2`)

Merged 176 upstream commits (no rebase). 18 conflicts; rule applied: keep
upstream's markup/a11y/security structure, re-apply the fork's Irish content,
`disabled_features` gates, seeding labels and homepage redesign on top.

Templates (all "merged": upstream structure + fork content):
- `account/settings.html`, `account/show.html`: upstream markup; fork feature gates kept.
- `document/search.html`: fork side kept, upstream's h2 heading change applied.
- `foirequest/body/body.html`, `body/correspondence.html`, `body/message/message.html`,
  `body/message/meta_container.html`: upstream structure; fork delivery/seeding labels kept.
- `foirequest/list.html`, `publicbody/snippets/publicbody_item.html`: upstream markup; Irish copy kept.
- `templates/footer.html`, `header.html`, `index.html`, `snippets/homepage_hero.html`:
  fork redesign kept, upstream a11y attributes folded in.

SCSS: `breadcrumb.scss`, `forms.scss`, `request/message.scss`, `root.scss` merged.
Upstream's palette variables ($blue-800, $blue-30, $yellow-300) do not exist in
the fork palette: focus ring uses `$pi-navy-dark`; unused `--shadow-*` vars dropped.

Lockfiles: `package.json` upstream + fork audit ignore (also now in
`pnpm-workspace.yaml`, which pnpm 12 reads); `pnpm-lock.yaml` regenerated;
`uv.lock` rebuilt from main's lock plus upstream's new packages (taking
upstream's lock wholesale pulled sentry-sdk 3 without the django/celery
extras). Bumps: djangorestframework 3.18.3, oauthlib 4.0.1, pillow 13.0.0,
soupsieve 4.1.4, weasyprint 70.0, cryptography 51.0.0, fido2 2.2.1.
`.pip-audit-ignore` emptied: pip-audit is clean.

Migrations: `bounce/0003_emailtoken` (new table, additive), `foirequest/0076_alter_foimessage_kind`
(choices only). Both reverse cleanly; `makemigrations --check` clean.

Known: `test_redaction_urls` fails identically on main (German URL path), not a regression.

Deployed 2026-12-02 (merge `302c7cb9a`; pre-merge main `c67c1a506` is the rollback ref). Lesson: upstream
raised the repo's pnpm to 12.x (`packageManager`), and prod was pinned to 9.15.5, so the first deploy
failed at `pnpm install` (and the restart handler still ran). The ansible pnpm pin must track
`package.json` `packageManager` on every sync; a stale pnpm 9 under `/usr/local` also shadowed the
new one and is now removed by a role task. Check this before deploying a sync.
