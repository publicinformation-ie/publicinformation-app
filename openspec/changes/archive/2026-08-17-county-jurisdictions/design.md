## Context

The seeders are one-way and idempotent. `seed_ireland_law` statically creates the `ireland` jurisdiction, the OIC body, and the single national FOI Act 2014 law (hardcoded `id=1`). `seed_public_bodies` reads the public-bodies CSV (`publicinformation-data/public/latest/public-bodies/public-bodies.csv`) and currently hardcodes `jurisdiction__slug: "ireland"` for every row (`seed_public_bodies.py:90`). It runs a two-pass import: pass 1 creates/updates bodies from rows; pass 2 sets the `parent` FK from `government_department_id`.

Key mechanics from `CSVImporter.import_row` (csv_import.py):

- Passing `jurisdiction__slug` resolves to a `Jurisdiction` that must already exist (`csv_import.py:198-208` raises `ValueError` otherwise).
- On **update** of an existing body it `pb.laws.clear()`s and re-adds the jurisdiction's laws (`:161-163`); on create it adds them (`:180-181`). So a county jurisdiction with zero laws would wipe any law each re-run unless the seeder re-adds it after `import_row`.
- Jurisdiction is written via `.update(**row)` on existing rows, so re-running the seeder does move already-seeded bodies to a new jurisdiction.

Motivation for the change: see proposal.md — Why. Behavior contract: see specs.

## Goals / Non-Goals

**Goals:**
- One jurisdiction per county/city council, derived deterministically from the dataset so it cannot drift from the data.
- Per-county assignment of local-authority bodies and (future) council-affiliated bodies, with the national law attached per-body so `get_applicable_law` resolves from `pb.laws` without the `DEFAULT_LAW` fallback.
- Idempotent, tested, no schema migration.

**Non-Goals:**
- No per-county `FoiLaw` rows (Option A/B rejected; the FOI Act is national).
- No GeoRegion geometry/region linkage (`Jurisdiction.region` stays null; no county GeoRegions imported).
- No template/UI changes; county jurisdiction pages render with the existing template.
- No migration of already-created `ireland`-jurisdiction laws or the OIC body.

## Decisions

**D1 — Jurisdiction derivation is data-driven, not a hardcoded map.**
Slug = LA dataset slug minus the `-council` suffix; name = LA name minus the trailing word `Council`. Alternatives considered: a hand-written 31-row mapping (more readable, but drifts when the dataset adds/renames councils; the current dataset's slugs are all clean suffix-stripping cases, verified for all 31). Trade-off: `Dun Laoghaire Rathdown County` loses the fada — accepted; a one-entry name override can be added later without changing the spec.

**D2 — County jurisdictions are created by a new `seed_ireland_jurisdictions` command.**
It reads the same CSV `DEFAULT_SOURCE` as `seed_public_bodies` and `get_or_create`s each county jurisdiction (`rank=2`, after `ireland`'s default rank 1). Alternatives considered: folding into `seed_ireland_law` (rejected — that command is intentionally static/CSV-free and would force a data dependency on a fixed command) and creating jurisdictions lazily inside `seed_public_bodies` (kept only as a defensive `get_or_create` fallback so a standalone `seed_public_bodies` run still works; `CSVImporter.get_jurisdiction` raises on a missing slug).

**D3 — Jurisdiction choice lives in the row transform, before the parent pass.**
`transform_row` takes a precomputed map built from the CSV: `LA row → county jurisdiction` and `government_department_id → county jurisdiction`. Pass 1 picks the jurisdiction per row (LA → own county; child → parent LA's county; else `ireland`). This works without the parent FK because a child's county is read from its own `government_department_id`, and keeps pass 2 (parent linkage) untouched. Alternative (derive jurisdiction from the parent object after pass 2) rejected — requires an extra update pass and breaks the "one pass sets everything" shape.

**D4 — The national law is re-added per body after `import_row` (Option C).**
Because `import_row` clears laws on update (`csv_import.py:161-163`), the seeder explicitly adds the FOI Act 2014 law (`FROIDE_CONFIG` `default_law`, id=1) to every body that landed in a county jurisdiction, on both create and update. The add is conditional on the law existing (`.filter(pk=...).first()`) so `seed_public_bodies` stays runnable without `seed_ireland_law`, and never creates the law itself. Alternatives rejected: Option A (rely on `DEFAULT_LAW` fallback — fragile if `default_law` is ever unset) and Option B (31 cloned law rows — duplication to keep in sync).

**D5 — No template changes.**
County jurisdiction pages use the stock `jurisdiction.html`. The known cosmetic gap (an empty "Get to know your right!" link when a jurisdiction has no laws, `jurisdiction.html:52`) is accepted as-is for county pages; bodies moved there are lawful, so request flows are unaffected.

## Risks / Trade-offs

- **Law wiped on re-run** → `import_row` clears `laws` on update; mitigated by D4 re-adding after every import (and covered by an idempotency test).
- **Jurisdiction facet grows to 32 entries** → county jurisdictions appear in the search facet and body pickers; accepted (this is the feature). If it becomes noisy, region-kind grouping would need GeoRegions — out of scope.
- **Derived names lack diacritics** (`Dun Laoghaire Rathdown`) → accepted; optional later name override, non-breaking.
- **Child-of-LA rule matches 0 rows today** → implemented and tested with synthetic CSV rows so it is correct when the dataset grows; no behavior change until then.

## Migration Plan

1. Run `seed_ireland_jurisdictions` (creates the 31 county jurisdictions; idempotent).
2. Run `seed_public_bodies` (moves LAs and any council children into county jurisdictions, attaches the national law; already-seeded bodies are updated in place via `source_reference`).
3. Rollback: re-running the old code path is not supported (seeder is one-way); in a dev/staging DB, delete the 31 county jurisdictions and re-run `seed_public_bodies` to restore `ireland` assignment. Production has no bodies yet, so this is effectively greenfield.

## Open Questions

- Should `Dun Laoghaire Rathdown County` carry the fada (`Dún`) via a name override? Deferrable; does not affect spec or tasks.
- When the dataset gains FOI-subject council children, do their `government_department_id`-linked parents remain the right signal for county assignment? Yes by current data shape; revisit only if `parent_id` semantics change.
