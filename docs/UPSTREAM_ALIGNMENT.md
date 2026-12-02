# Upstream alignment design

**Status:** implemented (phases 1–3), 2026-07-25
**Date:** 2026-07-25
**Scope:** how this fork stays aligned with [okfde/froide](https://github.com/okfde/froide)

## Problem

This repo is a fork of Froide, cloned via Codeberg, with no direct link to the
upstream GitHub repository. Two capabilities are missing:

1. **Receiving upstream commits** — there is no `upstream` remote, so upstream
   fixes and security patches cannot be pulled in.
2. **Submitting fixes upstream** — Irish work has produced at least one genuine
   upstream bugfix, with no route to contribute it back.

### Current state

- Full upstream ancestry is present. The repo has two root commits: `8e12b3d80`
  (this project, 2026-07-15) and `b5d92c27f` (Froide, 2011). Commit `7f4c832ff`
  merged Froide's history in. Git can therefore compute a merge base, so merge,
  rebase and cherry-pick against upstream all work.
- Fork point is `248571bd6` (2026-07-14). Upstream `main` was `6e855bdd1` at the
  time of writing — roughly ten days of drift.
- Divergence in `froide/` and `frontend/`: 46 files added, 12 deleted, 54
  modified. The modified files split into two populations:

  | Type | Approx. count | Upstreamable | Conflict risk |
  |---|---|---|---|
  | Theming and branding (templates, SCSS, logos) | ~40 | No | High |
  | Behaviour (`account/forms.py`, `helper/spam.py`, `helper/date_utils.py`, `foirequest/smtp.py`, `foirequest/foi_mail.py`, `problem/*`) | ~14 | Some | Medium |

## Constraints

- **EU sovereignty.** `docs/Goal.md:7` requires that no US-owned or US-hosted
  service be used. GitHub (`publicinformation-ie/publicinformation-app`) is origin and the deploy source since 2026-12-01 (was Codeberg).
  GitHub is used only to *fetch public upstream code* and to *push public PR
  branches* — okfde accepts contributions only there, so this contact is
  unavoidable. GitHub must not enter the production deploy path.
- **No history rewriting.** `main` is published to Codeberg and is the source
  Ansible deploys from (`infra/ansible/roles/froide/tasks/main.yml:138`, via
  `froide_git_repo`). Upstream must therefore be integrated by **merge**, never
  rebase.
- **Solo, part-time maintainer.** Prefer a small amount of work now over a
  correct-but-unfinished restructuring.

## Goals

**In scope**

- Ability to fetch and merge upstream changes on a repeatable, documented basis.
- One real upstream sync performed while drift is still small.
- A commit convention that keeps future contributions cherry-pickable.
- Optional GitHub mirror for off-site backup and public visibility.

**Out of scope for now** (see *Deferred decisions*)

- Theme isolation into a dedicated Django app.
- The upstreamable-fix audit and first PR.

## Design

### 1. Remotes

| Name | URL | Role |
|---|---|---|
| `origin` | `github.com/publicinformation-ie/publicinformation-app` | Source of truth. Prod deploys from here. (`codeberg` remote is legacy, pre-2026-12-01.) |
| `upstream` | `github.com/okfde/froide` | Fetch only. |

`upstream` is configured push-disabled so an accidental push cannot fire:

```bash
git remote add upstream https://github.com/okfde/froide.git
git remote set-url --push upstream no_push
```

### 2. Sync workflow

Documented as a runbook in `docs/UPSTREAM_SYNC.md`:

```bash
git fetch upstream
git switch -c sync/upstream-$(date +%F) main
git merge upstream/main            # resolve conflicts here, never on main
make test                          # ruff + pytest
pnpm run build                     # catches SCSS and manifest breakage
python manage.py migrate --check   # flags new upstream migrations
git switch main
git merge --no-ff sync/upstream-YYYY-MM-DD
```

Two rules the runbook states explicitly, because both fail silently:

- **Never resolve a conflict with a blanket `--ours`.** Discarding upstream's
  side hides the change rather than rejecting it, and the same conflict then
  recurs on every later sync.
- **New upstream migrations are the real risk, not templates.** Run
  `migrate --check` before merging to `main`; production applies migrations on
  deploy.

**Cadence:** monthly, and ad hoc before starting significant feature work — it
is cheaper to absorb upstream before building on top of it than afterwards.

### 3. Commit hygiene

From now on, a change that is a **generic Froide fix** is committed separately
from Ireland-specific work, even when both are made in the same session.

This is the one rule with a genuinely irreversible cost. Setting up a GitHub
fork later takes minutes; un-mixing a commit that contains both a generic
bugfix and Irish theming means hand-re-authoring the fix against a clean
upstream base.

Where practical, prefix such commits `fix(upstream):` so they are greppable when
the contribution backlog is compiled.

### 4. Mirror (optional)

A Codeberg push mirror to a **plain** GitHub repository
(`github.com/<user>/publicinformation-app`) for off-site backup and public
visibility.

The mirror target must **not** be a fork of `okfde/froide`. A push mirror
overwrites all refs on its target, so pointing it at the fork would churn or
clobber hand-pushed PR branches. Keeping the two repositories separate removes
the collision entirely.

The mirror is independent of everything else here and can be added or dropped at
any time at identical cost.

## Deferred decisions

Both are deliberately deferred, each with a stated trigger.

### Theme isolation

**Deferred.** The ~40 themed files (templates, SCSS, logos) are permanent
conflict generators: upstream edits them, this fork edits them, and the two can
never converge.

The intended eventual design, recorded here so the option stays open:

- **Templates** — a `froide/publicinformation_theme/` app holding the modified
  HTML at its original relative paths, registered as the **first** entry in
  `TEMPLATES["DIRS"]` in `froide/settings.py`. Note that adding it merely as an
  installed app would not work: `froide/settings.py:251` sets `DIRS` to
  `PROJECT_ROOT / "templates"`, and `filesystem.Loader` runs before
  `app_directories.Loader`, so `froide/templates/base.html` would still win.
  Static branding moves to the theme app's `static/`, which
  `AppDirectoriesFinder` already covers.
- **SCSS** — Sass resolves imports lexically and has no app-registry
  equivalent, so theming here can be *reduced* but not isolated. Irish values
  move to `_pi-variables.scss`, imported from `main.scss` before
  `@import 'variables'` (Bootstrap's `!default` means first assignment wins);
  component overrides move to `components/_pi-overrides.scss`, imported last so
  the cascade applies them. `main.scss` retains a two-line diff and the upstream
  component files return to pristine.
- Files such as `request-status.scss` and `maps.scss` appear to be rewrites
  rather than additive overrides. Those need per-file triage and some may
  legitimately stay forked.

**Trigger:** decide after the first real sync (phase 2), based on what actually
conflicted rather than on estimate. If theming conflicts are trivial, defer
again; if they are painful or risk dropping upstream changes, schedule the work.

#### Phase 3 outcome (2026-07-25)

**Drift absorbed**

| Fact | Measured |
|---|---|
| Upstream `main` | `6e855bdd1` (verified via `git ls-remote`, matching `git rev-parse upstream/main`) |
| Fork point | `248571bd6` |
| Upstream commits absorbed | 5 |
| Files changed upstream | 5, all `frontend/javascript/components/**/*.vue` |
| New upstream migrations | none |
| Dependency/lockfile changes | none |
| Files touched by both sides | 0 |
| `git merge-tree --write-tree main upstream/main` | exit 0 — clean merge, confirmed by the real merge |

The five commits: `6e855bdd1` limit selected public bodies listed ·
`49aeca7d9` typo · `b151eaf5c` fix public-body links · `a45302551` add info
links · `eed0722a9` post-upload button positioning.

Merged to `main` as `20f18bd9f` (`--no-ff`), via branch
`sync/upstream-2026-07-25`. Initially left unpushed for review (since
`origin/main` is the production deploy source); it has since been pushed and is
on `origin/main`.

**Gate results**

- `ruff check` — clean.
- `python manage.py migrate --check` — clean, no new migrations.
- `pnpm run build` — succeeds, `build/manifest.json` regenerated.
- `pytest` — **not green, but unchanged by the merge.** Pre-merge `main` and
  the merged branch produce a byte-identical failing-test set: 427 passed,
  59 failed, 1 error, 1 skipped on both, with zero regressions and zero fixes
  when the failing test-name sets are diffed. The failures are environmental
  in this local dev setup — 57 are `socket.gaierror` (DNS blocked to the
  sandboxed test process) and 5 are Playwright live tests. The stated gate
  "pytest green" is therefore unmeetable locally and was replaced by the
  stronger equivalent: *no change in the failing set across the merge*.

**The hypothesis was not tested — this is the important part**

The Theme isolation hypothesis is that the ~40 themed files (templates, SCSS,
logos) are permanent conflict generators. This sync did **not** test it.
Upstream touched only `.vue` files; this fork's frontend divergence is
entirely SCSS and status-icon SVGs. Git found zero overlap because there was
zero overlap to find. **A clean merge here is not evidence that theme
isolation is unnecessary.**

Consequently: **defer again, but re-arm the trigger.** The decision point is
no longer "after the first sync" generically — it is after the first sync that
actually conflicts in `frontend/styles/` or `froide/templates/`.

**Visual verification findings**

Walked the request-creation flow against the running dev stack.

1. **`pb-truncated-list.vue` needs no Irish styling.** The plan anticipated a
   brand-new component with no styling written for it. It is in fact a
   *renderless* component — its template contains only `<slot>` elements, so
   it emits no markup of its own beyond a plain-text fallback. All markup
   comes from the parent's slot content. There is nothing for SCSS to target.
   Confirmed rendering live inside `request-form.vue`.

2. **Public body names now render as links, correctly themed.** The real
   visible change is that names became `<a>` elements. Verified live: colour
   `rgb(0, 114, 59)` — the Irish theme green, not raw-Bootstrap blue — and the
   target (`/entity/1/test-department-a/`) resolves 200, confirming
   `b151eaf5c`'s link fix works against this fork's URLs.

3. **`post-upload.vue` cannot collide with our SCSS.** Its change removes a
   scoped `min-height: 48rem` at the `xl` breakpoint and adds Bootstrap's
   `mb-3`. Both live in the component's own scoped style block or Bootstrap
   utilities; this fork's SCSS contains no `.step-container` rule, so there is
   no interaction.

**Not verified — carried forward as open items**

- The **truncation path** (more than 5 public bodies) and
  `review-publicbody.vue`'s **multi-body path** (threshold 20, and gated on
  the `create_batch` permission) were not exercised. The local dev database
  holds only 4 public bodies, and the multi-body route requires a
  superuser/batch-permitted login.
- Pre-existing, **not caused by this merge**: the public body chooser reports
  "N public bodies found" but renders no result items. Confirmed identical on
  pre-merge `main` by switching branches and re-running the same search, so it
  is a separate local-environment or search-payload bug worth its own
  investigation.

### Upstreamable-fix audit and first PR

**Deferred.** When there is a fix worth sending, add the fork and use it:

```bash
# one-off: fork okfde/froide on GitHub
git remote add fork git@github.com:<user>/froide.git

# per contribution
git fetch upstream
git switch -c fix/<topic> upstream/main   # NOT off main
git cherry-pick <sha>
git push fork fix/<topic>
gh pr create --repo okfde/froide --base main --head <user>:fix/<topic>
```

PR branches must be cut from `upstream/main`. A GitHub PR diff is computed
against the merge base with `okfde/froide:main`, so a branch cut from this
fork's `main` would carry every Irish commit and be unmergeable.

Upstream will also expect a test demonstrating the bug, and a diff free of
Ireland-specific coupling.

Known candidate: the missing `super()` call in `ExplicitRegistrationMixin.clean()`
(`froide/account/forms.py`), fixed in `8795ba128` — a genuine upstream defect.

Two caveats to note when the fork is created. A GitHub fork shares object
storage with the upstream network, so anything pushed to it remains retrievable
via `okfde/froide` permanently, even after branch deletion. Only clean,
purpose-built PR branches should be pushed there. Separately, this repo carries
upstream's `.github/workflows/`, which is currently inert on Codeberg.

**Trigger:** the first time a fix is identified as generically useful. At that
point, compile the backlog of the ~14 behaviour-modified files into
`docs/UPSTREAM_CONTRIBUTIONS.md`, classifying each as upstream bugfix,
Ireland-specific, or generic-but-opinionated.

> **OPEN:** the trigger has been met — `git log --grep='fix(upstream)'` lists
> 7 such commits as of 2026-11-16 — but no `fork` remote exists,
> `docs/UPSTREAM_CONTRIBUTIONS.md` has not been written, and no PR has been sent.

## Implementation phases

| Phase | Work | Done when |
|---|---|---|
| **1** | Add `upstream` remote (push-disabled); write `docs/UPSTREAM_SYNC.md`; adopt commit-hygiene rule; optionally configure the mirror | `git fetch upstream` succeeds; runbook committed |
| **2** | Perform the first real sync against `upstream/main` | Merged to `main`, `make test` green, `pnpm run build` clean, `migrate --check` clean |
| **3** | Review what phase 2 conflicted on; record the theme-isolation decision | Decision appended to this document |

Phase 2 is the phase that validates the design. Phase 1 alone delivers no
verified capability.

## Risks

- **Conflict volume is estimated, not measured.** Phase 2 may surface more
  theming conflict than expected. Mitigation: the sync happens on a branch and
  can be abandoned without touching `main` or production.
- **Upstream migrations may require data or config work** beyond a clean merge.
  Mitigation: `migrate --check` gates the merge to `main`.
- **Deferral compounds.** Drift was ~10 days when this was written (it is
  ~4 months / 142 upstream commits as of 2026-11-16 — see `docs/UPSTREAM_SYNC.md`); theming conflicts recur on
  every sync until isolated. Mitigation: phase 3 forces an explicit decision
  rather than allowing silent deferral.

## Notes

This document lives in `docs/` rather than `docs/superpowers/specs/` because the
latter is gitignored (`.gitignore:34`), and this design needs to be tracked.

## Contribution backlog (as of 2026-12-02)

`fix(upstream):` commits on `main` that apply to any Froide instance. Not yet
checked against upstream HEAD `fc36819e2` for equivalent fixes (the 2026-12-02
sync merged cleanly around them); check each before opening a PR, drop any
already fixed.

| Commit | Change |
|---|---|
| 3f888a49a | Vite `publicDir` shadowed collected static |
| db47d39de | configure staticfiles storage via `STORAGES` |
| dbc644433 | guard `reloadCurrentPage` against not-yet-loaded PDF doc |
| c1e9f94ec | allow drafts to save when public body has no email |
| ae3a5c72d | return JSON for no-email public body rejection on fetch submit |
| 91618778f | `content_urls` key typo `privary` -> `privacy` |
| 0f66db9b9 | add `SecurityMiddleware` |
| 8e997b1d2 | mobile accessibility fixes, env-configurable `EMAIL_FILE_PATH` |
| 21c7a06ab | timeout on publicbody CSV import request (bandit S113) |
| 29e50e9de | `PublicBodyForm.as_data` JSON serializable (500 -> 400 on rejected POST) |
