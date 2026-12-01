# CI and security scanning

Triaged 2026-12-01. CI runs on GitHub Actions (`github.com/publicinformation-ie/publicinformation-app`, private; `origin`). The `codeberg` remote is legacy.

## Workflows

| File | What it does |
|---|---|
| `.github/workflows/ci.yml` | Upstream Froide CI: lint via prek, pytest matrix (Python 3.12/3.13/3.14) with PostGIS and Elasticsearch services. Triggers: push to `main` and `ci-scanning`, PRs to `main`. |
| `.github/workflows/security.yml` | ruff (with bandit `S` rules), `pip-audit`, `pnpm audit --prod`, gitleaks over full history. Triggers: push, PR, weekly Monday cron. |
| `.github/dependabot.yml` | Weekly npm/uv update PRs (fills the Renovate role). |

## Run locally

```bash
make ci            # test + audit-python + audit-js + secrets
make audit-python  # pip-audit over uv.lock, minus .pip-audit-ignore
make audit-js      # pnpm audit --prod, fails on critical
make secrets       # gitleaks over git history with .gitleaks.toml
```

Needs `uv`, `pnpm`, `gitleaks` (`brew install gitleaks`), the dev services from `docs/DEV_SETUP.md` (Postgres + Elasticsearch) and the GDAL/GEOS/MAGICK env vars. `make secrets` scans git history only; a plain `gitleaks dir .` also reads gitignored local files (terraform tfvars/state, `.env.prod`), which hold real secrets by design and are not in the repo.

## Ignore and skip lists

- **ruff `S`**: per-file ignores live in `pyproject.toml` (`[tool.ruff.lint.per-file-ignores]`), each with a reason. Tests ignore `S101/S105/S106/S311`. One real finding was fixed: missing timeout on the publicbody CSV import request (S113, commit `fix(upstream):`).
- **pip-audit**: `.pip-audit-ignore` lists vulnerability IDs whose fix needs a major/minor bump of a Django/Froide dependency (cryptography, DRF 3.18, oauthlib 4, pillow 13, soupsieve, weasyprint 70). Revisit after the upstream sync. `django-filingcabinet` and `dogtail` are git/URL requirements and cannot be audited.
- **pnpm audit**: gate is `--audit-level=critical`. `GHSA-ghv9-86vm-4v8m` (cross-spawn, Windows-only batch-file injection, reached via build-time `@hey-api/openapi-ts`) is ignored in `package.json` (`pnpm.auditConfig.ignoreGhsas`). The remaining high/moderate/low advisories are in transitive build-time tooling (vue compiler, webpack via filingcabinet, openapi-ts) and are not gated; they need upstream or `@okfde/filingcabinet` updates.
- **gitleaks**: `.gitleaks.toml` allowlists four upstream-history paths (deleted minified bundles, Travis config, example settings). No fork-authored findings.

## Known test status

See the "Test status" section below, kept current as failures are triaged.
