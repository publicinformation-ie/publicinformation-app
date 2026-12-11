# search role

Runs the shared search service ([publicinformation-search](https://github.com/publicinformation-ie/publicinformation-search)) as a sidecar on the production VPS, in its own compose project `search` (`{{ data_dir }}/search`).

| Container | Published | Memory limit |
| --- | --- | --- |
| `gateway` (FastAPI) | `127.0.0.1:{{ search_port }}`; Caddy serves it at `https://{{ search_host }}` | 256m |
| `meilisearch` | nothing; compose network only | 1g |

The index in `{{ data_dir }}/search/meili` is a derived copy and can be rebuilt from the producers.

## Vault variables

All are required, in `group_vars/all/vault.yml`. A full playbook run fails at this role until they exist.

| Variable | Value |
| --- | --- |
| `vault_meili_master_key` | Engine master key, at least 32 random bytes: `openssl rand -hex 32` |
| `vault_ghcr_read_token` | GitHub personal access token (classic) with `read:packages`, to pull the private gateway image |
| `vault_search_github_dispatch_token` | Fine-grained GitHub token with *Contents: write* on `publicinformation-web` only. May be `""`, which turns rebuild requests off |
| `vault_search_web_read_key_sha256` | sha256 (64 lowercase hex characters) of the web read key |
| `vault_search_web_ingest_key_sha256` | sha256 of the web ingest key |

Generate an API key and its hash (the plaintext goes to the consumer, only the hash to the vault):

```bash
key=$(openssl rand -hex 32); echo "key:    $key"; echo "sha256: $(printf %s "$key" | shasum -a 256 | cut -d' ' -f1)"
```

## Deploy

```bash
cd infra/ansible
ansible-playbook --vault-id default@.vault_pass playbook.yml --tags search,caddy
```

To upgrade the gateway, set `search_image_tag` in `group_vars/all/vars.yml` to a `main` commit SHA of publicinformation-search whose image has been built, then run the same command.
