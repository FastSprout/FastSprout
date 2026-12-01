## ADDED Requirements

### Requirement: Adapter-selected module composition
Boot SHALL collect the declarations selected by its adapters, activate each distinct module once, and use the module's own settings and native provider configuration. It SHALL pass an active host to each adapter and SHALL close acquired resources when the run ends.

#### Scenario: Two adapters select the same module
- **WHEN** two adapters select the same declaration
- **THEN** they receive the same facade activation and settings instance
- **AND** the module's providers and constructor resources are created and cleaned up once

### Requirement: Installed module dependencies
Boot SHALL find direct local module dependencies from installed distribution requirements and matching FastSprout module entry points. It SHALL activate dependencies before their consumers and provide their facades through the existing dependency injector without adding them to adapter selections.

#### Scenario: B requires A
- **WHEN** an adapter selects B and B's installed distribution requires A's module distribution
- **THEN** Boot activates A before B and injects A's facade into B
- **AND** the adapter selection remains unchanged

#### Scenario: Invalid dependency composition
- **WHEN** module dependencies form a cycle, a required local implementation is missing, or distinct declarations select the same facade
- **THEN** Boot raises FastSproutError before opening resources

#### Scenario: Startup fails after a dependency opens
- **WHEN** a consumer fails to start after its dependency opened resources
- **THEN** Boot closes the dependency's resources and propagates the failure


### Requirement: Structural composition contracts
The composition host and module graph SHALL have structural protocols in Boot's protocols package. Implementations SHALL consume those contracts without requiring callers to inherit concrete framework classes. Entry-point group names SHALL be named constants.

#### Scenario: Independent implementations satisfy the contracts
- **WHEN** independent classes implement the host or graph methods with their declared types
- **THEN** both supported type checkers accept them without framework inheritance
- **AND** facade access retains its concrete return type

### Requirement: Validate discovered entries
Boot SHALL validate loaded facade and module declarations before using them. Facade matching SHALL NOT require the entry point and facade class to share an import prefix.

#### Scenario: Facade is re-exported from another package
- **WHEN** an installed facade entry point re-exports the selected facade from a different package
- **THEN** Boot identifies its distribution and resolves its declared module dependencies

#### Scenario: Entry point is invalid or cannot be imported
- **WHEN** a discovered entry point cannot be loaded or returns an incompatible facade or module
- **THEN** Boot raises FastSproutError before resources are opened

### Requirement: Adapter execution and shutdown

Boot SHALL run adapters concurrently after startup succeeds. Normal completion of one adapter SHALL leave peers running. Adapter failure or cancellation of the Boot run SHALL stop and await running adapters before shared resources close.

#### Scenario: An adapter fails or the Boot run is cancelled
- **WHEN** an adapter fails or the caller cancels an active Boot run
- **THEN** all running adapters finish cancellation before module resources close
- **AND** Boot propagates the failure or cancellation
