# Production Ansible

Provisions and configures the `publicinformation.ie` production VPS (`inventory.yml`, host `vps-publicinformation-prod`). Roles run in order: `base` (host hardening, fail2ban, UFW), `docker`, `froide` (app deploy), `caddy` (reverse proxy, TLS, fail2ban jail for Caddy abuse), `netdata` (system monitoring).

```bash
ansible-playbook playbook.yml -i inventory.yml --ask-vault-pass
```

## Accessing Netdata

Netdata (system metrics dashboard) is installed by the `netdata` role but bound to `127.0.0.1:19999` only — it is never exposed on the public interface (UFW also has no allow rule for the port, as a second layer). Reach it via an SSH tunnel:

```bash
ssh -L 19999:127.0.0.1:19999 root@<vps-host>
```

Then open http://127.0.0.1:19999 in a browser. No login/auth is configured — access control is entirely "you have SSH access to the box."

Health alarms (e.g. disk, memory, load thresholds) email `dave@gingertechie.com` via a local `msmtp` relay through Scaleway TEM (see `roles/netdata/templates/msmtprc.j2`) — no further setup needed to receive alerts, only to view the live dashboard.
