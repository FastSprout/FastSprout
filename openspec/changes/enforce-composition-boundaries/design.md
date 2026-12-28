# Service composition and architecture checks

## Context

FST-189 defines the policy for FST-51. Existing import checks cover package dependencies but cannot decide aggregate ownership.

## Decisions

Document the permitted calls among actions, services, DataS, DataR and backends. Implement approved checks in dev.rules and run them in CI. Keep View and Gateway implementation outside this change.

## Risks and verification

Use a permitted workflow and a forbidden dependency as paired fixtures. A join alone does not establish an ownership violation.
