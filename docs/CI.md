# CI and security scanning

Triaged 2026-12-01; updated 2026-12-15. CI runs on GitHub Actions (`github.com/publicinformation-ie/publicinformation-app`, **public since 2026-12-15**; `origin`). The `codeberg` remote is legacy.

## Workflows

| File | What it does |
|---|---|
| `.github/workflows/ci.yml` | Upstream Froide CI: lint via prek, pytest matrix (Python 3.12 and 3.14 — the 3.13 translations step is dead) with PostGIS and Elasticsearch services. Triggers: push to `main`, `ci-scanning`, `sync/**`; PRs to `main`; `workflow_dispatch`. Changes touching only `docs/**`, `openspec/**` or root `*.md` are skipped (`paths-ignore`). Superseded PR runs are cancelled; push runs are grouped per commit and never cancelled. |
| `.github/workflows/security.yml` | One job `scan` running ruff (with bandit `S` rules), `pip-audit`, `pnpm audit --prod`, gitleaks over full history; every check step uses `if: ${{ !cancelled() }}` so all four report and any failure fails the job. Triggers: push to `main`/`ci-scanning`, PRs to `main`, weekly Monday cron. Not path-filtered (a secret can land in a doc). |
| `.github/dependabot.yml` | Weekly npm/uv update PRs (fills the Renovate role). |
| `.pre-commit-config.yaml` | Local hooks via `prek`, including gitleaks v8.30.1 (same version as CI). Blocks a secret before commit. |

## GitHub Actions quota (org-wide, learned 2026-12-15)

- Org `publicinformation-ie` (id `337692099`) is on **GitHub Free for organizations**: $12/month included compute = 2,000 Linux 2-core minutes at $0.006/min. The org has **no payment method**, so Actions on private repos **stop** when the allowance runs out until the 1st of the month — there is no overage and no budget-cap setting needed.
- **Public repos are free** (`publicinformation-app`, `publicinformation-data`); Dependabot-triggered update runs are free. Still private and billable: `publicinformation-web`, `publicinformation-search`, `publicinformation-news`.
- **`main` in this repo is protected (2026-12-23):** `lint`, `test (3.12)`, `test (3.14)` and `scan` must pass before a PR merges; force pushes and deletion are blocked. Admins can bypass. Docs-only PRs need the bypass, because `ci.yml` skips them and the required checks never report.
- **Branch protection and rulesets are unavailable** on private repos in a Free org (API returns 403) — do not rely on required checks there.
- Billing is reported per job, **rounded up to the whole minute**, so many tiny jobs waste minutes; hence the single `scan` job. Use `gh api "/organizations/337692099/settings/billing/usage?year=YYYY&month=M"` (the old `/orgs/.../settings/billing/actions` endpoint returns 410). Each item has `repositoryName`, `quantity` (minutes), `unitType`.
- Dec 1–15 2026 baseline (before the trim): app 1,324 chargeable min (661 of them `Froide CI` on push to `main`; security scans 184), web 378 (~10–12 min per deploy), search 51, news 42; Dependabot runs 275 (free). After the 2026-12-15 trim, private usage is about 25–27 min/day. Re-measure a normal week before drawing conclusions — 1–2 Dec included one-off setup and 17 Dependabot PRs.
- `publicinformation-app` was made public on 2026-12-15 after a full-history gitleaks scan (clean with `.gitleaks.toml`; 42 default-rule hits are all 2012–2018 upstream placeholders/old bundles). Its tracked files and history still contain the maintainer's personal email and the prod server IP/`ansible_user: root` in `infra/ansible/inventory.yml` — accepted as-is (not secrets).

## Run locally

```bash
make ci            # test + audit-python + audit-js + secrets
make audit-python  # pip-audit over uv.lock, minus .pip-audit-ignore
make audit-js      # pnpm audit --prod, fails on critical
make secrets       # gitleaks over git history with .gitleaks.toml
```

Needs `uv`, `pnpm`, `gitleaks` (`brew install gitleaks`), the dev services from `docs/DEV_SETUP.md` (Postgres + Elasticsearch), the GDAL/GEOS/MAGICK env vars and, on macOS, `gettext` and `pango` (`make test` compiles the German translations and sets the library path; see `docs/DEV_SETUP.md`). `make secrets` scans git history only; a plain `gitleaks dir .` also reads gitignored local files (terraform tfvars/state, `.env.prod`), which hold real secrets by design and are not in the repo.

## Ignore and skip lists

- **ruff `S`**: per-file ignores live in `pyproject.toml` (`[tool.ruff.lint.per-file-ignores]`), each with a reason. Tests ignore `S101/S105/S106/S311`. One real finding was fixed: missing timeout on the publicbody CSV import request (S113, commit `fix(upstream):`).
- **pip-audit**: `.pip-audit-ignore` holds one entry, `CVE-2026-137940` (Pillow `ImageMath` crash; no fixed release as of 2026-12-23, and nothing here calls `ImageMath`). Remove it once Pillow ships a fix. Add IDs only with a reason and date. `django-filingcabinet` and `dogtail` are git/URL requirements and cannot be audited.
- **pnpm audit**: gate is `--audit-level=critical`. `GHSA-ghv9-86vm-4v8m` (cross-spawn, Windows-only batch-file injection, reached via build-time `@hey-api/openapi-ts`) is ignored in `package.json` (`pnpm.auditConfig.ignoreGhsas`). The remaining high/moderate/low advisories are in transitive build-time tooling (vue compiler, webpack via filingcabinet, openapi-ts) and are not gated; they need upstream or `@okfde/filingcabinet` updates.
- **gitleaks**: `.gitleaks.toml` allowlists four upstream-history paths (deleted minified bundles, Travis config, example settings). No fork-authored findings.

## Known test status

`Froide CI` failed on every run from 2026-12-15 to 2026-12-23 with Elasticsearch index errors (`test_request_list_path_filter@sequential`, `index_not_found_exception`). Cause: the repo went public that day, so runners went from 2 to 4 pytest workers, and all workers shared one set of indices that some tests rebuild. Fixed by giving each worker its own index prefix (`Test.ELASTICSEARCH_INDEX_PREFIX` in `froide/settings.py`). Treat a new failure of this kind as a real bug, not a flake. Removing Elasticsearch is still deferred; see `docs/STATUS.md` §5.
