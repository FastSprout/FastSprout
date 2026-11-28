## ADDED Requirements

### Requirement: Local facade lifetime
Entering a Module SHALL yield its typed facade with dependencies resolved using a fresh injector, the supplied settings when present, and the optional configuration callback. Construction SHALL leave global registrations unchanged. Exiting or failing to enter SHALL release acquired constructor resources.

#### Scenario: Multiple entries
- **WHEN** the same module is entered in nested or concurrent contexts
- **THEN** each entry constructs its own facade and closes its own resources

#### Scenario: Startup fails
- **WHEN** construction raises after acquiring a resource
- **THEN** the resource is released and the error propagates
