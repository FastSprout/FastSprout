# SQL test isolation and upgrades

## Context

FST-68 delegates the remaining SQL test work to FST-61. The existing SQL backend and its transaction behavior stay in place.

FST-61 linked [testcontainers-python](https://github.com/testcontainers/testcontainers-python) as a reference.

## Decisions

Define container lifetime and worker ownership in Testing. Exercise the migration path from FST-62 separately from fresh table creation. Retain real commits for post-commit tests.

## Risks and verification

Run two workers against the same entity, fail one test and check cleanup from the other worker. Measure reuse before making performance claims.
