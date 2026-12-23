## ADDED Requirements

### Requirement: Independent adapter invocation state
Boot SHALL start adapter tasks without inheriting an unrelated caller's dependency cache, resource stack or argument bindings. It SHALL preserve the caller's state after the run.

#### Scenario: Boot starts within an action
- **WHEN** an action starts Boot and an adapter executes two independent action calls
- **THEN** each call receives and releases its own dependency resources
- **AND** the adapter does not inherit the caller's argument bindings
- **AND** the caller retains its own bindings after Boot finishes
