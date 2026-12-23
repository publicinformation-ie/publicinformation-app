# Applying the news crawler network isolation

Installs isolation only while `news_image` is empty; for the job see
`../ansible/roles/news/README.md`. Run from `infra/ansible`, with
this branch checked out. The gitignored vault password file exists only in the
main checkout, so every command below passes
`--vault-id default@../../../publicinformation-app/infra/ansible/.vault_pass`
(the path is relative to `infra/ansible`; `ansible.cfg` does not set a vault
password file).

## Before you start

- Keep a second SSH session open, and check you can reach the Hetzner Cloud
  web console (recovery path if SSH is ever lost).
- Check the names are free (and see "DNS" below):

  ```bash
  ssh root@SERVER 'cat /etc/resolv.conf; docker network ls; ip -br link; ufw status verbose'
  ```

  There must be no existing `pinews` network or `pinews0` interface.

## Apply

```bash
# 1. only the news role must be listed
ansible-playbook --vault-id default@../../../publicinformation-app/infra/ansible/.vault_pass playbook.yml --tags news --list-tasks
# 2. dry run
ansible-playbook --vault-id default@../../../publicinformation-app/infra/ansible/.vault_pass playbook.yml --tags news --check --diff
# 3. apply
ansible-playbook --vault-id default@../../../publicinformation-app/infra/ansible/.vault_pass playbook.yml --tags news
```

The dry run shows the two new files and the network creation as skipped; it
cannot enable the not-yet-existing unit or run the final `check`.

## What changes on the server

| Change | Detail |
|---|---|
| `/usr/local/sbin/news-firewall` | new script (`apply`, `check`) |
| `/etc/systemd/system/news-firewall.service` | new, enabled; runs `apply` at boot and with Docker |
| iptables | chains `NEWS-INPUT`, `NEWS-FORWARD`; jumps `INPUT`->`NEWS-INPUT`, `DOCKER-USER`->`NEWS-FORWARD` |
| ip6tables | chain `NEWS6`; jumps from `INPUT` and `DOCKER-USER`; `DOCKER-USER` and its `FORWARD` jump if absent |
| Docker | network `pinews`, bridge `pinews0`, IPv4 only |

Every DROP matches `-i pinews0`, so traffic from elsewhere (SSH, Caddy, the FOI
app, its containers) does not match. Docker and UFW are not restarted and no
UFW rule is edited.

## Verify

```bash
ssh root@SERVER '
  news-firewall check
  systemctl is-enabled news-firewall; systemctl is-active news-firewall
  iptables -S INPUT | head -5; iptables -nvL NEWS-FORWARD
  # public internet and DNS work:
  docker run --rm --network pinews alpine:3 wget -T 10 -qO /dev/null https://example.com && echo public-ok
  # the server and the metadata service do not:
  gw=$(docker network inspect -f "{{(index .IPAM.Config 0).Gateway}}" pinews)
  for t in $gw:22 $(hostname -I | cut -d" " -f1):22 169.254.169.254:80; do
    docker run --rm --network pinews alpine:3 nc -w 3 ${t%:*} ${t#*:} </dev/null && echo "BAD: $t open" || echo "blocked: $t"
  done'
curl -sSI https://foi.publicinformation.ie | head -1   # FOI app still fine
```

(Those commands pull `alpine:3` onto the server.) After the next planned reboot
and the next Caddy refresh timer run, run `news-firewall check` again.

## DNS

On a user-defined network the container asks Docker's `127.0.0.11`. Tested with
Docker 29:

| Upstream comes from | Asked from | Result |
|---|---|---|
| `/etc/resolv.conf`, `127.0.0.53` (Ubuntu + systemd-resolved) | the host | works; rules not involved |
| `/etc/resolv.conf`, any other resolver, private included | the host | works; rules not involved |
| `--dns` on the job, or `dns` in `/etc/docker/daemon.json`, public | the container | works |
| the same, private/link-local | the container | **fails** |

Check on the server: `cat /etc/resolv.conf`, `resolvectl status`, and
`cat /etc/docker/daemon.json` (the repo writes none; any `dns` there must be
public), then the `docker run ... wget` line above. Behaviour depends on the
Docker version, so trust that live test.

Because host-side resolution is not filtered, the job can look up any name the
server can (and could leak data through DNS lookups). It still cannot connect
to private addresses.

## Limits

- Whatever later runs the crawler **must** use `--network pinews` and run
  `news-firewall check` first (e.g. `ExecStartPre=`). A failed unit does not
  stop Docker (deliberately: it must not take the FOI containers down).
- Containers on `pinews` cannot talk to each other (private destinations).
- The server's public addresses are read when `apply` runs. After adding a
  floating IP: `systemctl restart news-firewall`.
- Public services hosted on this server (the FOI site by its public name) still
  work if reached via the CDN, but not by connecting to the server directly.
- `docker network prune` removes an unused `pinews`; `check` then fails and
  re-running the playbook recreates it.

## If something goes wrong

Drop the jumps (instant, nothing else is affected):

```bash
iptables -D INPUT -j NEWS-INPUT; iptables -D DOCKER-USER -j NEWS-FORWARD
ip6tables -D INPUT -j NEWS6; ip6tables -D DOCKER-USER -j NEWS6
```

If SSH is unreachable, run these from the Hetzner web console. As all rules
match `pinews0` only, a lockout is far more likely to be UFW or fail2ban.

## Remove completely

Stop the job first, remove `news` from `playbook.yml`, then on the server:

```bash
systemctl disable --now news-firewall
rm /etc/systemd/system/news-firewall.service /usr/local/sbin/news-firewall
systemctl daemon-reload
docker network rm pinews
iptables -D INPUT -j NEWS-INPUT; iptables -D DOCKER-USER -j NEWS-FORWARD
ip6tables -D INPUT -j NEWS6; ip6tables -D DOCKER-USER -j NEWS6
for c in NEWS-INPUT NEWS-FORWARD; do iptables -F $c; iptables -X $c; done
ip6tables -F NEWS6; ip6tables -X NEWS6
```

`DOCKER-USER` stays; it belongs to Docker.
