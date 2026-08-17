## Why

The production site is served on `app.publicinformation.ie`, but the intended product hostname is `foi.publicinformation.ie` ("FOI" as the site's identity). The current hostname is decommissioned entirely — old links are not preserved.

## What Changes

- **BREAKING**: The canonical production URL changes from `https://app.publicinformation.ie` to `https://foi.publicinformation.ie`.
- **BREAKING**: `app.publicinformation.ie` is decommissioned: its DNS record is removed, its Caddy vhost is removed, and its Bunny accelerated pullzone is retired manually.
- Django `DJANGO_SITE_URL` and `DJANGO_ALLOWED_HOSTS` point only at `foi.publicinformation.ie`.
- A new `foi` A record (origin IP, `accelerated = true`) replaces the `app` record, mirroring the existing accelerated-pullzone setup.
- Caddy serves the site for `foi.publicinformation.ie` (both the plain-HTTP origin-pull channel used by Bunny and the TLS edge).
- Smoke tests and the F1 `/protected` acceptance checks run against `foi.publicinformation.ie`.
- Runbook docs (`docs/PRODUCTION_DEPLOY.md`, `docs/PUBLISH_FOI_RESPONSES.md`) reference the new hostname.
- StatCounter project ids are unchanged; only the descriptive comment is updated.

## Capabilities

### New Capabilities
- `infra/production-domain`: the production domain configuration — DNS records, Django site URL/allowed hosts, Caddy vhost serving, and smoke-test endpoints. Establishes `foi.publicinformation.ie` as the sole production hostname and requires `app.publicinformation.ie` to be fully retired.

### Modified Capabilities
<!-- None — openspec/specs/ has no existing capabilities yet. -->

## Impact

- **Infrastructure (infra/)**: `infra/terraform/prod/dns.tf` (app→foi record swap, decommission app), `infra/ansible/group_vars/all/vars.yml` (`domain` var + StatCounter comment), `infra/ansible/roles/froide/templates/env.j2` (`DJANGO_ALLOWED_HOSTS`, `DJANGO_SITE_URL`), `infra/ansible/roles/caddy/templates/Caddyfile.j2` (vhost), `infra/ansible/roles/caddy/tasks/main.yml` (smoke-test + F1 URLs, comments).
- **Docs**: `docs/PRODUCTION_DEPLOY.md`, `docs/PUBLISH_FOI_RESPONSES.md`.
- **External systems (manual ops, out of repo)**: delete the orphaned `app` accelerated pullzone in the Bunny dashboard after cutover; note the StatCounter project's recorded domain.
- **Unaffected**: inbound mail domain `in.publicinformation.ie` (`FOI_EMAIL_DOMAIN`), email settings, Django application code, apex/www DNS records.
