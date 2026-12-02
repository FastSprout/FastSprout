## ADDED Requirements

### Requirement: Independent host activations
Boot SHALL activate each selected module once per host run, sharing its facade across that host's adapters. Concurrent hosts and later runs SHALL use separate facade and dependency resource instances and their own configured module settings.

#### Scenario: Concurrent hosts restart
- **WHEN** two hosts with different settings each run two adapters concurrently, and then both hosts run again
- **THEN** each host's adapters share its facade for that run
- **AND** different hosts and runs use separate facades and module dependency resources
- **AND** each dependency resource is closed after its host's adapters complete
