## 1. Terraform — DNS record swap

- [x] 1.1 In `infra/terraform/prod/dns.tf`, rename `bunnynet_dns_record.app` to `bunnynet_dns_record.foi` with `name = "foi"`, keeping type A → `hcloud_server.vps.ipv4_address`, `ttl = 300`, and `accelerated = true`; update the drift-exposure comment to reference `foi.publicinformation.ie`
- [x] 1.2 Run `terraform validate` and `terraform plan` in `infra/terraform/prod/` and confirm the diff shows the `foi` record created and the `app` record destroyed
- [x] 1.3 Run `terraform apply` and verify `dig foi.publicinformation.ie` resolves to the origin IP and `dig app.publicinformation.ie` returns no record

## 2. Ansible — domain variable and Django env

- [x] 2.1 In `infra/ansible/group_vars/all/vars.yml`, set `domain: foi.publicinformation.ie` and update the StatCounter comment to reference the `foi.publicinformation.ie` project (keep `statcounter_project_id`/`statcounter_security_code` unchanged)
- [x] 2.2 In `infra/ansible/roles/froide/templates/env.j2`, set `DJANGO_ALLOWED_HOSTS=foi.publicinformation.ie` and `DJANGO_SITE_URL=https://foi.publicinformation.ie`

## 3. Caddy — vhost and acceptance checks

- [x] 3.1 In `infra/ansible/roles/caddy/templates/Caddyfile.j2`, replace the site block header `http://app.publicinformation.ie, app.publicinformation.ie {` with `http://foi.publicinformation.ie, foi.publicinformation.ie {` and update the header comment to reference `foi.publicinformation.ie`
- [x] 3.2 In `infra/ansible/roles/caddy/tasks/main.yml`, update the fail2ban jail comment, the HTTPS homepage smoke-test URL, and the F1 `/protected` acceptance URL to `https://foi.publicinformation.ie/`

## 4. Docs — runbook references

- [x] 4.1 In `docs/PRODUCTION_DEPLOY.md`, replace the `https://app.publicinformation.ie/` reference with `https://foi.publicinformation.ie/`
- [x] 4.2 In `docs/PUBLISH_FOI_RESPONSES.md`, replace all four `app.publicinformation.ie` references (takedown page URL, login note, curl `--resolve` host, sitemap check) with `foi.publicinformation.ie`

## 5. Deploy and verify

- [x] 5.1 Run the production `ansible-playbook`; confirm the smoke-test (homepage 200) and F1 (direct `/protected` → 403/404) checks pass against `foi.publicinformation.ie`
- [x] 5.2 Verify externally: `curl -sS https://foi.publicinformation.ie/` → 200, and confirm no `app.publicinformation.ie` matches remain in the repository (terraform, ansible, docs)
- [x] 5.3 After a rollback window, manually delete the orphaned `app` accelerated pullzone in the Bunny dashboard and note the StatCounter project's recorded domain