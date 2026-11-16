# Objective

Have a website where users can submit FOI requests to public bodies in Ireland, who can respond, and the responses can be published on the site; think "WhatDoTheyKnow.com" for Ireland.

## Constraints

- Our solution must not use any US-owned or US-hosted service; this system must be fully EU-sovereign
- Wherever possible we will reduce cost, to ensure this system can run without revenue for a long time
- The project is being built and maintained by one user, part-time; complexity is our enemy
- When planning and implementing, we will do this in small "slices" / "user stories" / "product increments", both because this is best practice, but also to ensure our claude sessions are context-efficient and token-efficient

## Opportunities

- We have a structured list of all public bodies in Ireland and their email addresses
- We have a Hetzner account with a StorageBox (for backups) and a VPS (which we may not may not reuse)
- We have a domain publicinformation.ie that is managed via bunny.net
- We have a Scaleway account and use TEM for outbound email
- We have a Healthchecks.io account and use this for "dead man's switch" monitoring of scheduled jobs
- We have an Astro website with a style guide
- We have an UptimeRobot account for website monitoring
- We have Statcounter for website analytics
- We have identified Froide as the most attractive starting point to build on (https://github.com/okfde/froide); we previously tried using Alavateli but found it too heavy and had too much legacy baggage
- The user (me) has experience with software engineering, although is a little rusty; Has Javascript and Python experience, system design and implementation, Ansible, Terraform, Postgres and cloud infrastructure
- We have a Docker environment locally, and on the Hetzner VPS mentioned above
- We are aware of coding-efficiency "knowledge graph" tools such as Graphify and Codegraph that may be useful to analyse the existing Froide codebase and work in a token-efficient manner
- We have some existing FOI requests that could be "seeded" into the system, so it's not empty

## Challenges

The Froide system is built mainly by a German-speaking team, and the documentation is outdated (as per any nonprofit open source project). We may find it useful to update the documentation, to ensure our future sessions are efficient

## Roadmap

I suggest we start with a fully functioning development system first, before moving to a production system, so that any functional issues can be found and addressed cheaply and iterated quickly.

Status (2026-11-16): both stages are done — production runs at `https://foi.publicinformation.ie` (see `docs/PRODUCTION_DEPLOY.md`); open work is tracked in `docs/STATUS.md`.

## References

Some sibling repositories may be useful to refer to:
- ../publicinformation-data - contains open data for public bodies, including FOI details and requests
- ../publicinformation-web - contains an Astro website that consumes the above data and presents it neatly
