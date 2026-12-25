# search role

Runs the shared search service ([publicinformation-search](https://github.com/publicinformation-ie/publicinformation-search)) as a sidecar on the production VPS, in its own compose project `search` (`{{ data_dir }}/search`).

| Container | Published | Memory limit |
| --- | --- | --- |
| `gateway` (FastAPI) | `127.0.0.1:{{ search_port }}`; Caddy serves it at `https://{{ search_host }}` | 256m |
| `meilisearch` | nothing; compose network only | 1g |

The index in `{{ data_dir }}/search/meili` is a derived copy and can be rebuilt from the producers.

## Logs

The gateway runs with `--no-access-log`, because request lines contain what people search for; warnings and engine calls are still logged. Both containers keep at most 3 log files of 10 MB. The `command` in `compose-search.yaml.j2` repeats the image's own command, so check it when the gateway's Dockerfile changes.

## Vault variables

All are required, in `group_vars/all/vault.yml`. Add them before any full playbook run: the `froide` role runs first, so a missing one updates the app and then fails the play at this role.

| Variable | Value |
| --- | --- |
| `vault_meili_master_key` | Engine master key, at least 32 random bytes: `openssl rand -hex 32` |
| `vault_ghcr_read_token` | GitHub personal access token (classic) with `read:packages`, to pull the private gateway image |
| `vault_search_github_dispatch_token` | Fine-grained GitHub token with *Contents: write* on `publicinformation-web` only. May be `""`, which turns rebuild requests off |
| `vault_search_web_read_key_sha256` | sha256 (64 lowercase hex characters) of the web read key |
| `vault_search_web_ingest_key_sha256` | sha256 of the web ingest key |
| `vault_search_app_read_key` | Plaintext read key for the FOI app (`app-requests` scope); the template derives its sha256. Set it as `search_gateway_read_key: "{{ vault_search_app_read_key }}"` in `group_vars/all/vars.yml` at rollout step 5 of `docs/PRODUCTION_DEPLOY.md` (it becomes `DJANGO_SEARCH_GATEWAY_READ_KEY` in the app env) |
| `vault_search_app_ingest_key` | Plaintext ingest key for the FOI app (`app-requests` scope); the template derives its sha256. Set it as `search_gateway_ingest_key: "{{ vault_search_app_ingest_key }}"` in `group_vars/all/vars.yml` at rollout step 3, after the content review (it becomes `DJANGO_SEARCH_GATEWAY_INGEST_KEY` in the app env). Must differ from the read key |

The two app keys go into the vault in plaintext: `openssl rand -hex 32` each. For a web key, generate the key and its hash (the plaintext goes to the consumer, only the hash to the vault):

```bash
key=$(openssl rand -hex 32); echo "key:    $key"; echo "sha256: $(printf %s "$key" | shasum -a 256 | cut -d' ' -f1)"
```

## Deploy

```bash
cd infra/ansible
ansible-playbook --vault-id default@.vault_pass playbook.yml --tags search,caddy
```

To upgrade the gateway, set `search_image_tag` in `group_vars/all/vars.yml` to a `main` commit SHA of publicinformation-search whose image has been built, then run the same command.
