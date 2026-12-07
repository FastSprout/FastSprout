## ADDED Requirements

### Requirement: Adapter-selected module composition
Boot SHALL collect the declarations selected by its adapters, activate each distinct module once, and use the module's own settings and native provider configuration. It SHALL pass an active host to each adapter and SHALL close acquired resources when the run ends.

#### Scenario: Applications import Boot using the public package
- **WHEN** an application imports Boot from fastsprout.boot
- **THEN** it receives the concrete runtime
- **AND** importing only Adapterable, Bootable and Hostable leaves the runtime unloaded

#### Scenario: Two adapters select the same module
- **WHEN** two adapters select the same declaration
- **THEN** they receive the same facade activation and settings instance
- **AND** the module's providers and constructor resources are created and cleaned up once

#### Scenario: An adapter retains a closed host
- **WHEN** an adapter retains its host after the Boot run ends
- **THEN** the host releases the facade instances after module cleanup

### Requirement: Installed module dependencies
Boot SHALL find direct local module dependencies from installed distribution requirements and matching FastSprout module entry points. It SHALL activate dependencies before their consumers and provide their facades through the existing dependency injector without adding them to adapter selections.

#### Scenario: B requires A
- **WHEN** an adapter selects B and B's installed distribution requires A's module distribution
- **THEN** Boot activates A before B and injects A's facade into B
- **AND** the adapter selection remains unchanged

#### Scenario: A required installed module declares an invalid distribution identity
- **WHEN** an installed distribution located for a required package publishes a module contract but omits its metadata Name or declares a different canonical name
- **THEN** Boot raises a framework error naming the required package and its consumer before activation
- **AND** unrelated installed module records with no metadata Name do not block healthy selections

#### Scenario: A selected facade has a contract but no distribution name
- **WHEN** an installed contract matches the selected facade and its distribution metadata has no non-empty Name
- **THEN** Boot raises a framework error naming the facade before activation
- **AND** an unrelated inline selection can still start

#### Scenario: Installed entry-point metadata contains invalid UTF-8
- **WHEN** an installed distribution has invalid UTF-8 only in an unrelated entry-point group
- **THEN** any readable module entries remain discoverable
- **AND** invalid UTF-8 in the module entries of a selected or required package raises a framework error before activation

#### Scenario: An installed entry-point group contains a malformed assignment
- **WHEN** an installed distribution contains a malformed entry-point line
- **THEN** readable module entries remain discoverable for inspection
- **AND** syntax errors in unrelated groups do not prevent activation
- **AND** a malformed module group in a selected or required package fails before activation

#### Scenario: A required package declares an implementation without a contract
- **WHEN** a selected module depends on a package publishing a FastSprout implementation without a public contract entry point
- **THEN** Boot fails before activation and names both the incomplete package and its consumer
- **AND** an unrelated inline module is unaffected

#### Scenario: A required package's recorded entry-point file cannot be read
- **WHEN** a required package records its entry-point file but that file is missing or unreadable
- **THEN** Boot fails before activation, preserving the underlying read error
- **AND** unrelated inline selections still run

#### Scenario: A facade is outside the module's active dependency graph
- **WHEN** a module requests a known facade without a dependency edge for the current host, including when a package marker is inactive
- **THEN** Boot prevents dependency injection from constructing the facade outside its module or borrowing another selection's activation
- **AND** an explicit provider configured by the requesting module can still supply the dependency

#### Scenario: A required distribution is not installed
- **WHEN** a selected module has an active installed-package requirement with no installed distribution
- **THEN** Boot identifies the missing distribution and its consumer before opening resources
- **AND** installed ordinary dependencies need no FastSprout entries and inactive requirements add no dependencies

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

Boot SHALL run adapters concurrently after startup succeeds. Normal completion of one adapter SHALL leave peers running. Adapter failure, cancellation of an adapter, or cancellation of the Boot run SHALL stop and await running adapters before shared resources close.

#### Scenario: Consumer and dependency own resources
- **WHEN** a dependency and its consumer each acquire resources
- **THEN** the dependency starts before the consumer
- **AND** the consumer's resources close before the dependency's resources, on normal shutdown and partial startup failure
- **AND** both resources receive the original startup failure during cleanup

#### Scenario: Consumer startup is cancelled
- **WHEN** cancellation interrupts a consumer's resource provider during startup
- **THEN** its provider is finalized before the dependency's resources are closed
- **AND** Boot propagates cancellation
- **AND** the consumer's resource receives that cancellation

#### Scenario: Cleanup fails during cancellation
- **WHEN** a consumer resource fails while handling cancellation
- **THEN** Boot closes its dependency's resources and propagates the cleanup error
- **AND** the original cancellation remains available as the error's context

#### Scenario: An adapter fails and shutdown raises more errors
- **WHEN** an adapter fails, a peer raises during shutdown, and a module resource raises during cleanup
- **THEN** the peer has access to the active host until it stops
- **AND** Boot closes the consumer's resources before the dependency's resources
- **AND** both adapter errors remain available through the module cleanup error's context


#### Scenario: An adapter fails or the Boot run is cancelled
- **WHEN** an adapter fails or the caller cancels an active Boot run
- **THEN** all running adapters finish cancellation before module resources close
- **AND** Boot propagates the failure or cancellation

#### Scenario: An adapter is cancelled independently of Boot
- **WHEN** an adapter exits with cancellation while its peers are still running
- **THEN** Boot stops and joins the peers before closing shared module resources
- **AND** the Boot caller receives cancellation

#### Scenario: An adapter leaves a module stream suspended between reads
- **WHEN** a module is closing and one of its streams is waiting for the consumer's next read
- **THEN** the stream closes before its module's provider is disabled
- **AND** shutdown failure or cancellation reaches the suspended stream
- **AND** further reads cannot revive that activation

### Requirement: Static diagnostics for visible ownership violations
The optional Pylint plugin SHALL report when a declared public facade field or a typed facade property statically re-exports another installed module's native action or action group. The check SHALL inspect entry-point declarations without importing application modules.

#### Scenario: An installed consumer copies a provider's public group
- **WHEN** a consumer assigns a provider facade's native group to its own public field
- **THEN** the plugin reports the re-export at the consumer's declaration
- **AND** storing the dependency privately or calling the action through the provider's facade is allowed

#### Scenario: An installed distribution has an unreadable metadata file
- **WHEN** an installed module publishes readable contract entry points but its distribution metadata is not valid UTF-8
- **THEN** unrelated module selections still start
- **AND** selecting that facade or requiring that package raises a FastSprout error before activation with the decoding error as its cause

#### Scenario: An installed facade exposes a group through a property constructor
- **WHEN** a property created with the built-in property constructor has an inferable getter returning an already exposed native group
- **AND** another registered facade assigns that property directly to its public field
- **THEN** the ownership linter reports the re-export without evaluating the getter
- **AND** it does not speculate when the getter result or group's method order cannot be inferred

#### Scenario: An example installs separately packaged local modules
- **WHEN** a caller installs the example Service B distribution and selects only B in an adapter
- **THEN** package resolution installs A through B's versioned requirement
- **AND** Boot starts A from the installed metadata without exposing A through the adapter
- **AND** the quote uses A's pricing and B's own budget policy with the same invocation context

#### Scenario: An example module validates changes before promotion
- **WHEN** a pull or merge request targets development or main
- **THEN** the example runs lint once, tests and type checking on supported Python versions, and builds package artifacts
- **AND** a same-repository development-to-main promotion, branch push, or tag does not repeat those jobs
- **AND** the example workflows do not publish packages

#### Scenario: Repository type checking includes independent example distributions
- **WHEN** the repository checks framework and example source on Python 3.12–3.14
- **THEN** the type checker resolves both example distributions from their own source roots without installing them as framework dependencies
- **AND** the type check still validates the public example facade imports


### Requirement: Explicit facade exports define dependency access
Installed modules SHALL expose public imports only through their declared facade and its assigned __all__. The optional Pylint plugin SHALL identify violations even in TYPE_CHECKING blocks without loading the facade.

#### Scenario: An installed consumer imports a private name
- **WHEN** a module imports a name not exported by another module's facade or imports a module's internal implementation
- **THEN** the installed plugin reports the source location
- **AND** imports through the public facade and within the consumer's own module remain valid

#### Scenario: A facade is accessed through an alias
- **WHEN** a consumer uses an alias or the qualified name of another module's facade
- **THEN** the same explicit export rules apply
- **AND** a readable facade entry remains checkable despite unrelated malformed metadata

#### Scenario: Independent modules share a namespace
- **WHEN** installed or editable modules share an import namespace
- **THEN** the plugin distinguishes their ownership from distribution file records or editable project locations

#### Scenario: An independent host fails during startup
- **WHEN** a module fails to start while another Boot host is active
- **THEN** the failed host does not reach its adapters and does not finish until its resources close
- **AND** the other host retains its active facade, settings, and resources
- **AND** a retained host stops serving facades when its own run ends
