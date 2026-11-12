## Why

Users cannot currently find public bodies of a specific county: all 31 county and city councils, and every other body, sit in a single `ireland` jurisdiction. Add a jurisdiction per county so county-local government and its affiliated bodies can be browsed and filtered per county, and so each county gets its own "Freedom of Information in …" landing page.

## What Changes

- Create 31 county `Jurisdiction` records, one per `local_authority` body in the public-bodies dataset, in a new (idempotent) seed command. Jurisdiction slug = the LA's dataset slug minus the `-council` suffix (e.g. `carlow-county`, `cork-city`, `limerick-city-and-county`, `dun-laoghaire-rathdown-county`).
- `seed_public_bodies` assigns jurisdiction per row instead of hardcoding `ireland`:
  - `local_authority` bodies → their own county jurisdiction.
  - Bodies whose `government_department_id` resolves to a local authority (i.e. whose `parent` is a local authority) → that LA's county jurisdiction. Matches 0 rows in the current dataset but keeps the seeder correct as the data grows.
  - Everything else (departments, national bodies, OIC) → unchanged, `ireland`.
- Each moved body also gets the single national FOI Act 2014 law (id=1) in its `laws` M2M (Option C), so `get_applicable_law` resolves via `pb.laws` and does not rely on the `DEFAULT_LAW` fallback.
- County jurisdictions remain lawless (no `FoiLaw` rows) and their `region` FK stays null (no GeoRegion data involved).
- Seeding stays idempotent; tests extended to cover county jurisdiction creation, per-county assignment, the child-follows-parent rule, and law-on-body behavior.

## Capabilities

### New Capabilities

- `public-bodies/county-jurisdictions`: county-level jurisdictions derived from the public-bodies dataset, and assignment of local-authority bodies (and bodies whose parent is a local authority) to their county jurisdiction with the national FOI law attached.

### Modified Capabilities

<!-- No existing spec covers the public body directory or seeding; the existing
     specs (infra/production-domain, site-content) are unaffected at spec level. -->

## Impact

- `froide/publicbody/management/commands/` — new `seed_ireland_jurisdictions.py` (or extension of `seed_ireland_law.py`) plus changes to `seed_public_bodies.py`.
- `froide/publicbody/management/commands/tests/` — new/updated tests.
- No DB migration: `Jurisdiction`, `PublicBody`, `FoiLaw` models are unchanged.
- Existing `ireland` jurisdiction, law id=1, and OIC body are untouched; the seeder remains one-way and idempotent.