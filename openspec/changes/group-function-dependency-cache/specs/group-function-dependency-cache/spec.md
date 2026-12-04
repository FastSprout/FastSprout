## ADDED Requirements

### Requirement: Repeated group function references share an invocation cache

Function actions exposed by a group with declared dependencies SHALL retain a stable provider identity per group and dependency configuration while the action is referenced.

#### Scenario: An invocation uses the same group action twice
- **WHEN** two dependencies refer to the same group action with unchanged, nonempty group dependencies
- **THEN** the action resolves once per invocation
- **AND** the same action on another group with declared dependencies remains independent

#### Scenario: Concurrent invocations use the same group action
- **WHEN** independent invocations concurrently resolve the same group action more than once
- **THEN** each invocation resolves the action once and receives its own result

#### Scenario: An invocation disables dependency caching
- **WHEN** an invocation resolves the same group action twice with `use_cache=False`
- **THEN** the action executes for each dependency

#### Scenario: Group dependencies change
- **WHEN** a group's dependency markers change between action lookups
- **THEN** a new lookup uses the new dependencies
- **AND** a previously obtained action retains its previous dependencies
- **AND** restoring the original dependency markers reuses a still-referenced original action

#### Scenario: A group stores its action
- **WHEN** a group and its stored actions for multiple dependency configurations have no external references
- **THEN** garbage collection can reclaim the group and all its actions
- **AND** a group without weak-reference support requires no additional declarations
