## Purpose

Lets users find and browse the local government of any Irish county: one jurisdiction per county/city council, with council bodies and council-affiliated bodies assigned to their county while a single national FOI law governs requests.

## ADDED Requirements

### Requirement: County jurisdictions are derived from the public-bodies dataset

The seeding process SHALL create one `Jurisdiction` per `local_authority` body in the public-bodies dataset. A county jurisdiction's slug SHALL be the local authority's dataset slug with the trailing `-council` removed, and its name SHALL be the local authority name without the trailing word `Council`. County jurisdictions SHALL be ordered after the national jurisdiction.

#### Scenario: Seeding creates all county jurisdictions

- **WHEN** the county-jurisdiction seeder runs against a dataset containing the 31 local authorities
- **THEN** 31 `Jurisdiction` records exist with slugs `carlow-county`, `cork-city`, `limerick-city-and-county`, `dun-laoghaire-rathdown-county` and names `Carlow County`, `Cork City`, `Limerick City and County`, `Dun Laoghaire Rathdown County`

#### Scenario: Re-running does not duplicate jurisdictions

- **WHEN** the county-jurisdiction seeder runs twice
- **THEN** exactly one jurisdiction exists per county

### Requirement: Local-authority bodies are assigned to their county jurisdiction

A seeded public body of type `local_authority` SHALL have its `jurisdiction` set to the county jurisdiction derived from its own slug.

#### Scenario: A county council lands in its county

- **WHEN** `Carlow County Council` is seeded
- **THEN** its jurisdiction is the `carlow-county` jurisdiction

### Requirement: Bodies whose parent is a local authority follow the parent's county

A seeded public body whose `government_department_id` resolves to a local authority SHALL be assigned to that local authority's county jurisdiction.

#### Scenario: A council-affiliated body follows its council

- **WHEN** a body's parent (`government_department_id`) is `Dublin City Council`
- **THEN** the body's jurisdiction is the `dublin-city` jurisdiction

### Requirement: The national FOI law is attached to bodies in county jurisdictions

Every public body assigned to a county jurisdiction SHALL carry the national Freedom of Information Act 2014 law in its `laws` set, so an applicable law resolves directly from the body. Re-importing the dataset SHALL NOT remove this association.

#### Scenario: A county body can select the national law

- **WHEN** a body in a county jurisdiction has an applicable law resolved
- **THEN** the Freedom of Information Act 2014 law is returned

#### Scenario: Re-import preserves the law association

- **WHEN** the seeding process runs again over the same dataset
- **THEN** bodies in county jurisdictions still carry the Freedom of Information Act 2014 law in their `laws` set

### Requirement: Non-local bodies remain in the national jurisdiction

Departments, national public bodies, and mediator bodies SHALL keep the `ireland` jurisdiction.

#### Scenario: A department stays national

- **WHEN** a `department` body is seeded
- **THEN** its jurisdiction remains `ireland`

### Requirement: County jurisdictions carry no law or region

A county jurisdiction SHALL have no `FoiLaw` associated with it and no `GeoRegion` linked, the national law being attached to bodies directly rather than to the jurisdiction.

#### Scenario: A county jurisdiction has no laws of its own

- **WHEN** the jurisdictions belonging to a county are queried for their laws
- **THEN** the county jurisdiction has no laws
- **AND** its `region` is unset
