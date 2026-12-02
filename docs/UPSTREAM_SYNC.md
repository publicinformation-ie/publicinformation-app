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

## Cadence

Monthly, plus ad hoc before starting significant feature work — it's
cheaper to absorb upstream before building on top of it than to untangle
the two afterwards.

> **OPEN:** the only sync so far is `20f18bd9f` (2026-07-25). As of
> 2026-11-16 the local `upstream/main` ref is 142 commits ahead of this
> branch (re-fetch before relying on that number), so the monthly cadence
> has lapsed and upstream security fixes since July have not been absorbed.
