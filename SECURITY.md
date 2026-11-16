# Security Policy

This repository is **publicinformation.ie**, an Irish fork of
[Froide](https://github.com/okfde/froide). It is maintained independently of
upstream Froide / FragDenStaat.

## Reporting a vulnerability

Please report vulnerabilities privately. Do not open a public issue.

> **OPEN:** a dedicated security contact (e.g. `security@publicinformation.ie`
> and/or a `/.well-known/security.txt` served by Caddy) has not been set up
> yet. Until then, use the site contact address shown on the site's About page.

Please include the affected URL or component, the steps to reproduce, and what
an attacker could achieve.

## Scope

| Area | Where | Report to |
|---|---|---|
| Fork-specific code: `froide/emailconnect_adapter/`, `froide/practice/`, `froide/seeding/`, Irish settings/templates | this repo | us |
| Production infrastructure: `infra/ansible/`, `infra/terraform/`, Caddy config | this repo | us |
| Generic Froide code (anything that also affects other Froide instances) | `froide/` | us **and** upstream: https://github.com/okfde/froide/security |

If a fix applies to generic Froide, we commit it separately as
`fix(upstream): …` so it can be offered upstream (see `CLAUDE.md`).

## Supported versions

Only the current production deployment (built from `main`) is supported.

## Current security work

Open security findings and hardening work are tracked in
[`docs/STATUS.md`](docs/STATUS.md).
