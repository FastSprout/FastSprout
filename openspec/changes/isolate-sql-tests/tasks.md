# Tasks

## 1. SQL contexts (FST-61, FST-68)

- [ ] 1.1 Document container reuse and shutdown policy. Verify two consecutive runs, including cleanup after failure.
- [ ] 1.2 Run concurrent pytest-xdist workers with identical entity names and keys. Check table contents, bindings and teardown independently.
- [ ] 1.3 Evaluate rollback isolation alongside real commits. Document cleanup guarantees and show how to override a test resource.

## 2. Migrations (FST-61)

- [ ] 2.1 Verify the migration entry point from FST-62 and test upgrading a populated prior schema separately from creating a fresh database.
