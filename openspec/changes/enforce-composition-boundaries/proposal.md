# Service composition and architecture checks

## Why

Service and DataS both support reads. Developers need to know when to join data, compose actions in a workflow or introduce a separate read model.

## What Changes

Document the permitted calls among actions, services, DataS, DataR and backends. Implement approved checks in dev.rules and run them in CI. Keep View and Gateway implementation outside this change.

## Capabilities

### New Capabilities

- `enforce-composition-boundaries` — Service composition and architecture checks.

## Impact

FST-189 defines the policy for FST-51. Existing import checks cover package dependencies but cannot decide aggregate ownership.
