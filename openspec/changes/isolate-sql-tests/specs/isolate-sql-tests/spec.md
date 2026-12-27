# SQL test isolation and upgrades

## Purpose

SQL test contexts create tables and commit writes. Concurrent workers need isolation even when they reuse a database container.

## ADDED Requirements

### Requirement: Independent workers

SQL test contexts SHALL isolate worker data, entity bindings and teardown.

#### Scenario: Two workers create identical primary keys and one exits

- **WHEN** two workers create identical primary keys and one exits
- **THEN** the other worker retains its own rows and bindings.

### Requirement: Upgrade coverage

Migration tests SHALL exercise an existing database with representative rows.

#### Scenario: A test upgrades the preceding schema

- **WHEN** a test upgrades the preceding schema
- **THEN** the current model reads the expected data after the upgrade.
