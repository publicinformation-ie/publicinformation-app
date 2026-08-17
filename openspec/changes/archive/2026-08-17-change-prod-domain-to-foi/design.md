## Context

See proposal.md — Why/What. The production hostname `app.publicinformation.ie` currently lives in five infra files plus two runbook docs (see proposal Impact). No Django application code hardcodes the domain: `Production` settings read `DJANGO_SITE_URL` / `DJANGO_ALLOWED_HOSTS` from env (`froide/settings.py:114,421,970`). The site sits behind a Bunny CDN accelerated pullzone whose origin pull always hits the VPS on plain HTTP port 80 with the site hostname as Host (`Caddyfile.j2` comments). The DNS zone is managed by Terraform (`infra/terraform/prod/dns.tf`); the pullzones themselves are computed/dashboard-managed and not declared in Terraform.

## Goals / Non-Goals

**Goals:**
- Establish `foi.publicinformation.ie` as the sole production hostname (DNS, Django env, Caddy vhost, smoke/F1 checks, docs).
- Fully decommission `app.publicinformation.ie` (no DNS, no vhost, no repo references, old pullzone retired).
- Keep the CDN origin-pull path working on the new hostname without breaking on the :80 auto-redirect.

**Non-Goals:**
- No 301 redirect from `app` to `foi` — user chose full decommission; old links are not preserved.
- No change to mail infrastructure (`in.publicinformation.ie`, `FOI_EMAIL_DOMAIN`), apex/www DNS, or Django application code.
- No change to StatCounter project ids — only the descriptive comment.

## Decisions

### D1: Mirror the existing app DNS pattern for foi (A record → origin, accelerated = true)
`infra/terraform/prod/dns.tf`: rename `bunnynet_dns_record.app` to a `foi` record (`name = "foi"`, type A → `hcloud_server.vps.ipv4_address`, `accelerated = true`), and drop the `app` record entirely. Terraform destroys `app` and creates `foi`; Bunny auto-provisions a new accelerated pullzone for `foi`, matching the current `app` setup exactly (per the record's drift-exposure comment, keeping `accelerated` explicit remains deliberate).
- Alternative considered: CNAME `foi` → `publicinformation.b-cdn.net` (like apex/www). Rejected — that targets the base pullzone rather than replicating the proven accelerated-per-hostname arrangement `app` uses today.

### D2: Caddy serves foi with the explicit plain-HTTP listing retained
`Caddyfile.j2`: replace the site block `http://app.publicinformation.ie, app.publicinformation.ie {` with `http://foi.publicinformation.ie, foi.publicinformation.ie {`, keeping the explicit `http://` host so the :80 origin-pull channel is not 308-redirected (Bunny's accelerated pullzone pulls origin over plain HTTP; the auto-redirect would cause the documented infinite-redirect loop). TLS via the same DNS-01 `dns bunny` directive auto-issues a cert for the new hostname.

### D3: Django env points only at foi
`env.j2`: `DJANGO_ALLOWED_HOSTS=foi.publicinformation.ie` and `DJANGO_SITE_URL=https://foi.publicinformation.ie`. No `app` host remains, so any residual Host header for `app` is rejected with 400 by Django — acceptable for a full decommission.

### D4: Cutover order — Terraform first, then Ansible
1. `terraform apply` (creates `foi`, removes `app`).
2. `ansible-playbook` (deploys env.j2 + Caddyfile; its smoke tests + F1 checks already target `https://foi.publicinformation.ie`).

Ansible-first would break the in-playbook smoke tests (foi would not resolve yet), so Terraform must go first. See Risks for the resulting provisioning window.

### D5: Old pullzone retired manually, after a rollback window
The `app` accelerated pullzone is dashboard-managed (computed, not in Terraform) and its origin (`http://app.publicinformation.ie:80`) will error once Caddy stops serving that host. Deleting it is a manual Bunny dashboard step deferred until the new hostname is verified stable, so it remains available as a rollback target during the window.

## Risks / Trade-offs

- [Provisioning race after terraform apply: Bunny's new `foi` pullzone may lag DNS, so the playbook's HTTPS smoke tests can fail transiently] → Smoke tests already use `retries: 10, delay: 5`; run the playbook again if needed, and verify manually with `curl --resolve foi.publicinformation.ie:443:<origin-ip>`.
- [Old `app` pullzone keeps polling a decommissioned origin] → Delete it in the Bunny dashboard only after `foi` is verified (D5); also a rollback safety net in the interim.
- [Rollback requires manual pullzone recreation] → Keep the `app` pullzone alive through the rollback window; rollback = restore `app` record in Terraform + revert env.j2/Caddyfile and redeploy.
- [StatCounter comment mentions the old project] → Comment updated to the new hostname; the dashboard project's recorded domain is a manual note, not a code change.

## Migration Plan

1. Commit the infra + docs changes (Terraform, Ansible vars/templates/tasks, two runbook docs).
2. `terraform apply` in `infra/terraform/prod/` — creates `foi` A record, destroys `app`.
3. Verify DNS: `dig foi.publicinformation.ie` → origin IP; `dig app.publicinformation.ie` → no record.
4. Run `ansible-playbook` — deploys env.j2 + Caddyfile; smoke + F1 checks run against `foi`.
5. Verify: `curl --resolve foi.publicinformation.ie:443:<origin-ip> /` → 200; `/protected/foi/does-not-matter.pdf` → 403/404.
6. After a rollback window: manually delete the orphaned `app` accelerated pullzone (Bunny dashboard) and note the StatCounter project's recorded domain.

## Open Questions

None — decisions D1–D5 and the migration plan resolve all unknowns that could affect scope or behavior.