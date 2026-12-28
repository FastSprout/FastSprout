# SQL test isolation and upgrades

## Why

SQL test contexts create tables and commit writes. Concurrent workers need isolation even when they reuse a database container.

## What Changes

Define container lifetime and worker ownership in Testing. Exercise the migration path from FST-62 separately from fresh table creation. Retain real commits for post-commit tests.

## Capabilities

### New Capabilities

- `isolate-sql-tests` — SQL test isolation and upgrades.

## Impact

FST-68 delegates the remaining SQL test work to FST-61. The existing SQL backend and its transaction behavior stay in place.
