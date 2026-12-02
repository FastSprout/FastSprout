## ADDED Requirements

### Requirement: Module providers during facade construction
Native actions called during facade construction SHALL resolve their dependencies using the module's configured providers and settings before falling back to global providers. The framework SHALL NOT modify action instances to establish this scope, and explicitly created injectors SHALL retain their own providers.

#### Scenario: Concurrent facade construction
- **WHEN** two modules construct their facades concurrently and each calls a native slotted action group
- **THEN** each action receives its own module's settings
- **AND** an independent injector continues to use its own providers

#### Scenario: Child task outlives module activation
- **WHEN** a task created during facade construction attempts to resolve a native action dependency after module cleanup or failed startup
- **THEN** the framework raises a FastSprout error

### Requirement: Independent Boot adapter provider scope
Boot SHALL start adapter tasks without inheriting the caller's facade construction providers and SHALL restore the caller's provider scope after the run.

#### Scenario: Boot runs during facade construction
- **WHEN** a facade factory starts Boot and an adapter calls a native action
- **THEN** the adapter uses its own provider scope
- **AND** the factory retains its module provider scope after Boot finishes
