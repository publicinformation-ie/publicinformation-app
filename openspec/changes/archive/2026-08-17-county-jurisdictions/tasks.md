## 1. County jurisdiction seeder

- [x] 1.1 Add derivation helpers for county jurisdiction slug (LA dataset slug minus `-council`) and name (LA name minus trailing `Council`), with a documented mapping of all 31 local authorities
- [x] 1.2 Create `froide/publicbody/management/commands/seed_ireland_jurisdictions.py`: reads the public-bodies CSV (`DEFAULT_SOURCE`), `get_or_create`s one `Jurisdiction` per `local_authority` row (derived slug/name, `rank=2`), idempotent
- [x] 1.3 Add `froide/publicbody/management/commands/tests/test_seed_ireland_jurisdictions.py` covering: all local-authority rows produce jurisdictions with correct derived slugs/names (incl. `carlow-county`, `cork-city`, `limerick-city-and-county`, `dun-laoghaire-rathdown-county`), non-LA rows create no jurisdictions, and re-running is idempotent

## 2. seed_public_bodies jurisdiction assignment

- [x] 2.1 In `seed_public_bodies.handle()`, precompute from the CSV: LA row → county jurisdiction slug, and `government_department_id` → county jurisdiction slug (defensive `get_or_create` so a standalone run works without the new command)
- [x] 2.2 Change `transform_row` to pick `jurisdiction__slug` per row: `local_authority` → its own county; body whose `government_department_id` is a local authority → that LA's county; everything else → `ireland`
- [x] 2.3 After `import_row`, re-add the national FOI Act 2014 law (default_law, id=1) to each body that landed in a county jurisdiction, on both create and update (compensating for `CSVImporter.import_row` clearing `laws` on update); add conditionally — skip when the law does not exist, never create it
- [x] 2.4 Update `test_seed_public_bodies.py` with scenarios from the spec: a local-authority row lands in its county jurisdiction and carries the FOI law; a body whose `government_department_id` resolves to a local authority follows that county; a department stays `ireland`; re-running preserves the law association (idempotency)

## 3. Verification

- [x] 3.1 Run `ruff check` and the seeder test files (`test_seed_ireland_jurisdictions.py`, `test_seed_public_bodies.py`, `test_seed_ireland_law.py`)
- [x] 3.2 Run `seed_ireland_jurisdictions` then `seed_public_bodies` against the real dataset in the dev DB; confirm 31 county jurisdictions, the 31 local authorities moved out of `ireland` with the FOI law attached, and `ireland` retaining departments/national bodies/OIC
