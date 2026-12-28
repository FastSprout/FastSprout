# Boot

## Purpose

Define explicit adapter composition, shared module activation, and ownership of configuration and resources. Contract publication and runtime implementation are separate increments.

## ADDED Requirements

### Requirement: Explicit adapter module selection
Each adapter SHALL accept `include(*modules)` to select the modules it exposes. One call SHALL accept individual declarations or an unpacked collection containing different module types. Selection SHALL remain passive and SHALL NOT select modules for other adapters.

#### Scenario: A shared selection contract does not depend on Modular
- **WHEN** an interface implements the common selection protocol
- **THEN** it can declare the type it selects without importing Modular into Common
- **AND** Boot's adapter contract retains its typed module selection
- **AND** runtime inspection resolves the concrete module type for Common, Boot, and REST selections

#### Scenario: REST exposes two modules while MCP exposes one
- **WHEN** REST includes an unpacked collection of catalog and orders modules and MCP includes only catalog
- **THEN** REST exposes the declared HTTP capabilities of both modules and MCP exposes only catalog's declared MCP capabilities
- **AND** registration creates no settings, services, connections, or servers

### Requirement: Explicit Boot adapter composition
Boot SHALL accept its application adapters through `Boot(*adapters)` and expose `await boot.run()` for adapter-owned run loops. Adapter execution SHALL be asynchronous and support structurally compatible implementations without a mandatory framework base class or closed transport list.

#### Scenario: Compose application interfaces before running
- **WHEN** a consumer constructs Boot with adapters that own their run loops and awaits run without arguments
- **THEN** Boot runs the selected interfaces on one module runtime
- **AND** the consumer needs no coordinating coroutine or hand-written action forwarding handlers

#### Scenario: An external ASGI server owns the REST run loop
- **WHEN** a Gunicorn ASGI worker starts the app returned by `api.asgi(Boot(api))`
- **THEN** the FastAPI lifespan uses Boot to activate that worker's selected modules and register their bound REST actions
- **AND** lifespan shutdown closes those modules without starting another HTTP server

### Requirement: Shared activation across adapters
Boot SHALL collect the modules selected by its adapters and activate each shared module once per Boot run. Adapter selection SHALL NOT create separate module settings, DI ownership, or resource lifetimes. Dependency and invocation scopes SHALL retain their existing isolation rules.

#### Scenario: Three adapters select the same module
- **WHEN** REST, MCP, and events adapters include the same catalog module and run in the same Boot composition
- **THEN** catalog starts once and all three interfaces use that activation
- **AND** independent incoming calls retain isolated invocation context and scoped dependencies
- **AND** catalog resources close once after the adapters stop

### Requirement: One public module selection path
Module inclusion SHALL occur through adapters. Boot SHALL collect their selections and SHALL NOT expose a second include operation for modules or settings overrides. A module selected by several adapters SHALL require no additional registration on Boot.

#### Scenario: Run without including modules on Boot
- **WHEN** adapters include catalog and the consumer composes them through Boot
- **THEN** awaiting run activates the selected catalog module without a Boot inclusion call
- **AND** Boot does not offer an include method as an alternative registration path

### Requirement: Internal dependencies do not broaden interface exposure
Modules required only by a selected module's configured dependencies SHALL participate in dependency resolution and activation without a separate Boot inclusion API. Resolving a dependency SHALL NOT automatically expose its capabilities through the calling module's adapters.

#### Scenario: An included module requires an internal local module
- **WHEN** REST includes orders and the configured local orders provider requires catalog, which REST has not selected
- **THEN** Boot resolves and activates the required local catalog provider as a dependency
- **AND** catalog is available through the active host while the adapter's selection still contains only orders
- **AND** REST does not publish catalog capabilities merely because orders depends on them

#### Scenario: A dependency marker is inactive for the current host
- **WHEN** installed metadata lists a known module behind a marker that did not contribute a dependency to the active graph
- **THEN** implicit injection cannot construct its facade outside its module or borrow an unrelated activation
- **AND** an explicit provider configured by the consuming module can still supply the dependency

#### Scenario: Run the packaged monolith example
- **WHEN** the local quote adapter selects only the installed Service B module
- **THEN** Boot discovers Service A from Service B's distribution requirements and runs a quote through both facades
- **AND** the quote and upstream price retain the same invocation identity

#### Scenario: Independent hosts configure an internal dependency
- **WHEN** two hosts select orders and require different settings for their internal catalog dependency
- **THEN** each host uses its configured catalog module and settings without changing global state
- **AND** neither host needs an extra adapter or exposes catalog through orders' adapter

### Requirement: Explicit per-module activation settings
Settings definition, sources, validation, and module-local configuration SHALL belong to the module. Boot and adapter APIs SHALL NOT accept separate module-settings arguments or aggregate settings for matching. All adapters sharing an activation SHALL use that module's own selected settings.

#### Scenario: Configure a shared module for an isolated test
- **WHEN** a test configures catalog within its module composition and several adapters include that module
- **THEN** their catalog calls use that module activation's settings without forwarding settings through Boot or the adapters
- **AND** another activation can use different module-local settings without changing global environment values

### Requirement: Explicit settings construction belongs to the module caller
The caller SHALL construct and validate the module's settings model with any required arguments before passing the instance to Module. Activation SHALL use that optional instance without calling a settings factory. Settings configuration SHALL NOT select or expose an otherwise unselected module.

#### Scenario: Module-local settings are invalid
- **WHEN** a caller constructs settings with invalid required values
- **THEN** native settings validation reports the error before an instance can be supplied to Module
- **AND** configuration does not add another module or change adapter exposure

#### Scenario: Modules use the same settings class independently
- **WHEN** independently configured module declarations receive different instances of the same settings class
- **THEN** each activation uses its own module-local configuration
- **AND** no global settings-class matcher assigns configuration from one activation to another

### Requirement: Passive module composition
Module construction and adapter inclusion SHALL NOT instantiate settings, services, or resources. Module SHALL retain its supplied settings instance unchanged, or None when omitted. Boot SHALL coordinate activation without taking a separate settings collection.

#### Scenario: A module has no settings
- **WHEN** Module(Facade) is selected by an adapter
- **THEN** its settings remain None without implicit configuration creation
- **AND** selection does not create resources or start services

### Requirement: Minimal host access
For custom local composition callbacks, `Hostable` SHALL expose read-only activity and `get[F: Facadeable](type[F]) -> F`, without startup or shutdown methods. Retrieving an unavailable facade or accessing a closed host SHALL raise RuntimeError.

#### Scenario: Adapter retrieves its concrete facade type
- **WHEN** an adapter requests a registered facade from its active host
- **THEN** the result retains the concrete facade type and its public member types
- **AND** a structural host implementation needs no lifecycle methods to satisfy the public protocol

#### Scenario: Host cannot provide a facade after shutdown
- **WHEN** a saved host is used after its activation has ended
- **THEN** requesting a facade raises RuntimeError

### Requirement: Concurrent adapter execution
Boot SHALL finish module startup before running its adapters concurrently on the active host. Adapters SHALL own their concrete interface setup and execution. Normal completion of one adapter SHALL leave other adapters running; Boot SHALL finish normally after all adapters complete.

#### Scenario: A finite adapter completes while servers remain active
- **WHEN** a finite adapter completes normally while web and events are still running
- **THEN** web and events continue serving against the shared module activation
- **AND** completion of the finite adapter does not close shared resources

### Requirement: Coordinated failure and shutdown
On adapter failure, cancellation, or shutdown, Boot SHALL coordinate termination of the adapters before closing their shared module resources. Boot SHALL report failures and release acquired resources exactly once, including when an adapter fails during startup.

#### Scenario: Adapter failure releases resources
- **WHEN** one adapter raises an exception while other adapters are running
- **THEN** Boot stops the remaining adapters before closing the activated module resources and propagates the failure
- **AND** no active host is left behind

#### Scenario: An adapter fails to start after another has started
- **WHEN** one adapter is running and another fails to initialize
- **THEN** Boot stops the started adapter and closes the shared module resources
- **AND** incomplete startup is not reported as ready

#### Scenario: An adapter is cancelled independently of Boot
- **WHEN** an adapter exits with cancellation while its peers are still running
- **THEN** Boot stops and joins the peers before closing shared module resources
- **AND** the Boot caller receives cancellation

### Requirement: Independent module activations
Independently configured hosts and modules SHALL retain their own selected settings, dependency scopes, services, and resources even when they share implementation or settings classes. Restarting SHALL create a new activation without reviving old handles.

#### Scenario: Concurrent hosts use different settings
- **WHEN** two hosts activate the same module with different settings instances
- **THEN** concurrent calls use the settings and resources selected for their own host
- **AND** closing one host does not close the other host's resources

#### Scenario: An installed consumer fails during an independent request
- **WHEN** two Boot hosts run the same installed consumer with different settings, and one rejects a request while the other has a request open
- **THEN** the rejected request's resource receives that error and closes once
- **AND** the other host still calls the installed provider and completes with its own settings and request context

#### Scenario: An installed consumer and its provider restart
- **WHEN** another run of the same Boot instance starts after the installed provider's module settings have changed
- **THEN** the new consumer calls a fresh activation of that provider with the changed settings
- **AND** a facade from the previous run stays closed even while the new activation serves the same request

### Requirement: Dependency validation and startup rollback
Boot SHALL detect missing module dependencies and cycles before opening resources. Dependencies SHALL start before consumers, resources SHALL close in reverse order, and partial startup failure SHALL unwind resources already opened.

#### Scenario: Invalid composition has no startup side effects
- **WHEN** a selected module dependency is missing or cyclic
- **THEN** Boot reports the invalid composition before constructing settings or opening resources

#### Scenario: An installed dependency is already active
- **WHEN** the module graph includes a facade already active in the current context
- **THEN** Boot rejects the run before configuring or opening resources for any module in the graph
- **AND** the existing activation remains active

#### Scenario: An active distribution requirement is absent
- **WHEN** an installed module in the selected graph declares an active requirement whose distribution is missing
- **THEN** Boot reports the missing distribution before activating any modules
- **AND** installed requirements that expose no module entry point do not enter the activation graph

#### Scenario: An unrelated nameless package coexists with a cycle
- **WHEN** the selected dependency graph has a cycle and an unrelated package has no distribution name
- **THEN** Boot reports the cycle in dependency order before activating modules

#### Scenario: An unreadable module contract shadows a valid installed copy
- **WHEN** a required module resolves first to a distribution whose name is missing and whose module contract is unreadable
- **THEN** Boot reports the invalid required distribution before activating modules
- **AND** a valid copy later on the import path cannot hide the error

#### Scenario: An installed entry-point file cannot be decoded
- **WHEN** Boot encounters a distribution with an undecodable entry-point file
- **THEN** unrelated inline modules can still start
- **AND** a dependency on that named distribution fails before activation with a FastSprout error preserving the decoding failure
- **AND** when a readable contract identifies the directly selected facade, that selection also fails before activation with the decoding error as its cause
- **AND** entries under a damaged section header are not treated as contracts from the preceding section
- **AND** the same isolation applies if decoding fails while recovering from malformed entry points
- **AND** recovery also reports a required distribution if its entry-point file disappears after the initial parsing error

#### Scenario: An entry-point import exits the process
- **WHEN** an installed contract or implementation raises `SystemExit` during import
- **THEN** an unrelated inline module can still start
- **AND** a required entry fails before activation with a FastSprout error preserving the exit as its cause
- **AND** user interrupts and task cancellation still propagate

#### Scenario: A required implementation fails validation
- **WHEN** reading a required implementation's facade, settings, configuration, or help raises an error
- **THEN** Boot reports a FastSprout error naming the distribution and preserving the original cause before activation
- **AND** existing FastSprout errors, user interrupts, and task cancellation still propagate

#### Scenario: A selected facade's readable contract fails to load
- **WHEN** an entry point's already-loaded target is the selected facade but loading that entry fails
- **THEN** Boot reports a FastSprout error with the original failure before activation
- **AND** an unrelated inline module can still start

#### Scenario: An installed contract fails validation
- **WHEN** checking an entry point's facade contract raises an error
- **THEN** an unrelated inline module can still start
- **AND** a dependency on that package fails before activation with a FastSprout error preserving the original cause
- **AND** selecting that invalid facade also reports a FastSprout error with the original cause
- **AND** user interrupts and task cancellation still propagate

#### Scenario: An unreadable entry-point file belongs to a selected facade's distribution
- **WHEN** a selected facade's source appears in an installed distribution's file records
- **AND** that distribution's entry-point metadata cannot be read or decoded
- **THEN** the source file alone does not establish that the facade is an entry-point contract
- **AND** a local facade can start when no readable contract or required dependency connects it to the error
- **AND** when a readable contract identifies the facade, Boot reports the original read error before activation

#### Scenario: A required package has an unclosed FastSprout entry-point header
- **WHEN** a required distribution has an unclosed FastSprout entry-point section header and the standard parser finds no module entries
- **THEN** Boot reports invalid module metadata before activation instead of treating the distribution as a non-module dependency
- **AND** unrelated inline modules can still start

#### Scenario: Later startup failure unwinds earlier modules
- **WHEN** a module fails after its dependencies have started
- **THEN** Boot closes already opened resources in reverse order
- **AND** the failed host never becomes available to an adapter

### Requirement: Discovery does not activate implementations
Discovery SHALL use installed package metadata and standard entry points. Discovering a contract and selecting a provider SHALL NOT activate it. Selecting a remote provider SHALL avoid importing its local implementation and runtime dependencies.

#### Scenario: Discovery orders installed modules without activation
- **WHEN** Boot discovers a selected module and its installed module dependency
- **THEN** it orders the dependency before the consumer without configuring either module or opening its resources

#### Scenario: An unrelated entry-point group contains invalid UTF-8
- **WHEN** an installed distribution has invalid UTF-8 only inside an identifiable non-FastSprout entry-point group
- **THEN** Boot ignores the unrelated group and uses the readable FastSprout entries, if any
- **AND** encoding damage in a FastSprout group or an ambiguous location still fails startup when the distribution is required

#### Scenario: An installed module declares the wrong distribution name
- **WHEN** an installed requirement resolves to module metadata declaring a different normalized package name
- **THEN** Boot reports the required and declared names before activating modules
- **AND** an unrelated malformed distribution does not block an inline module

#### Scenario: An explicitly included module supplies a dependency
- **WHEN** an adapter explicitly includes a module required by another selected module
- **THEN** Boot uses the included declaration for that dependency
- **AND** Boot does not import the implementation named by that dependency's installed entry point

#### Scenario: Remote selection keeps the local runtime unloaded
- **WHEN** discovery encounters a module whose provider is already selected as remote
- **THEN** the public contract remains available without importing or configuring the local implementation

#### Scenario: An installed facade exposes an event contract
- **WHEN** discovery imports a facade that exports a native event type
- **THEN** the contract is available without loading a broker or registering an event bus provider
- **AND** importing the event runtime explicitly still provides the standard event bus and decorators

### Requirement: Environment and connection configuration
Module activation SHALL support module-owned environment configuration and named connection/session factories. A single configured connection SHALL have an unambiguous default; multiple connections SHALL be selectable by name without leaking configuration into business logic or requiring a Boot settings registry.

#### Scenario: An operation needs a data router
- **WHEN** a module service or DataS operation declares a `DataR` dependency without a configured provider
- **THEN** it receives a managed router without manual registration
- **AND** its transaction commits on success and rolls back on failure
- **AND** a configured provider still takes precedence

#### Scenario: SQL sources resolve in the current context
- **WHEN** bound SQL entities resolve their signposts from the current execution context
- **THEN** DataR, SQL queries, and joins use the same resolved signposts
- **AND** queries validate the resolved source type and joins reject different sources
- **AND** concurrent contexts can query the same entity classes against separate sources

#### Scenario: An installed module reads its default settings from the environment
- **WHEN** a module configures its default settings from its own environment variables
- **THEN** the module validates and retains those settings for the activation before the adapter starts
- **AND** a later activation reads the environment again
- **AND** an explicitly supplied settings instance takes precedence over the environment defaults
- **AND** the same lifecycle applies when a module reads its defaults from an opted-in dotenv file

#### Scenario: Multiple connections are selected explicitly
- **WHEN** two named connections are configured and a dependency requests one by name
- **THEN** Boot supplies the corresponding factory
- **AND** an unknown name produces a configuration error instead of selecting an arbitrary connection

#### Scenario: Closing one data router connection fails
- **WHEN** a module's data router is closing and one of its connection finalizers fails
- **THEN** the router still releases its remaining connections
- **AND** the cleanup error propagates

#### Scenario: Rolling back one of several connections fails
- **WHEN** a data router cannot roll back one connection
- **THEN** it attempts rollback on the remaining connections in the existing order and releases them
- **AND** an explicit failed abort closes the router context without committing pending writes on exit

#### Scenario: Concurrent acquisitions share a data router connection
- **WHEN** concurrent callers first request the same connection in one data router context
- **THEN** the router opens that connection once and shares it between the callers
- **AND** if the context closes during acquisition, the router releases the connection and rejects the pending acquisitions
- **AND** a connection acquired after closure starts receives the original closing error or cancellation

#### Scenario: An existing data router context is entered again
- **WHEN** a caller enters the same router instance while its context is active or its connections are closing
- **THEN** the router raises a FastSprout error without replacing the original context
- **AND** the router can be entered again once cleanup finishes

### Requirement: Readiness and graceful shutdown
Boot SHALL distinguish successful startup from incomplete or failed initialization and SHALL provide health/readiness information appropriate to the host. Shutdown SHALL coordinate adapter termination and module cleanup before reporting the runtime as closed.

#### Scenario: Failed initialization never reports readiness
- **WHEN** a required module resource fails during startup
- **THEN** readiness remains unavailable or false
- **AND** shutdown releases resources acquired before the failure

#### Scenario: An adapter observes a running host
- **WHEN** Boot completes module startup and gives the host to its adapters
- **THEN** `Hostable.active` reports that the host can provide its facades
- **AND** readiness ends before module cleanup begins
- **AND** `Boot.run()` waits for module cleanup before returning or propagating a failure

### Requirement: One Boot entry point starts selected modules and interfaces
Boot SHALL provide a Typer CLI to select an execution mode and start the application's interfaces under one Boot. The application SHALL declare its modules in Python code. Startup parameters SHALL use pydantic-settings, with server settings separate from module settings. REST startup SHALL launch an ASGI server without an application-specific FastAPI entrypoint.

#### Scenario: Run one installed module independently
- **WHEN** a module author supplies a package-local `boot.py` and a console script
- **THEN** the command starts that Boot with the selected module and its installed dependencies
- **AND** importing the module from a monolith or resolving it as a dependency neither imports nor starts its local Boot
- **AND** packages without a local Boot remain valid

#### Scenario: Launch installed terminal commands
- **WHEN** a wheel declares one console script pointing to `boot.launch` for a Console group
- **THEN** the installed command starts the selected interface over the same declared modules without a FastSprout command prefix
- **AND** invalid CLI input reports an error on stderr and exits with status 2 after cleanup
- **AND** async callers can still await `boot.run()` on their existing event loop

#### Scenario: Share a module selection between groups
- **WHEN** a project declares `Boot(console, network, modules=(catalog, orders))`
- **THEN** each group selects its interfaces through `InterfaceGroupable`
- **AND** both groups receive actions from the same activation without modifying reusable interface declarations
- **AND** dependencies passed through `internal` remain private
- **AND** a shared worker stops sibling interfaces before releasing its modules

#### Scenario: Share a Network worker
- **WHEN** Boot starts a Network with HTTP applications and native listeners
- **THEN** each worker shares one activation of the selected modules across all interfaces
- **AND** specific HTTP prefixes take precedence over a root application
- **AND** startup failure and normal shutdown close listeners and applications in reverse order before releasing modules

#### Scenario: Import an existing proto3 contract
- **WHEN** a developer runs `fastsprout boot generate schema books.proto --output schemas.py`
- **THEN** Boot SHALL compile the file and its imports and emit typed FastSprout schemas with the original field numbers and wire types
- **AND** Boot SHALL reject unsupported oneof fields, ambiguous names and existing output files

#### Scenario: Select groups with literal names
- **WHEN** a service uses `@all_in` with no arguments
- **THEN** each active compatible interface SHALL receive its actions without starting extra adapters
- **WHEN** a service uses `@all_in("network", "console", exclude={"grpc"})`
- **THEN** Common SHALL select REST, Web, MCP, CLI and TUI by default
- **AND** explicit method declarations SHALL override generated defaults
- **AND** mypy and Pyright SHALL reject unknown group and interface names
- **AND** the messaging group SHALL infer subscriptions only from single Event arguments unless an explicit event subscription exists

#### Scenario: Add service code to an existing project
- **WHEN** a developer runs `fastsprout boot generate service` with an OpenAPI JSON or proto3 file
- **THEN** Boot SHALL create a new Python package containing typed schemas and services with `@all_in` declarations
- **AND** Boot SHALL leave existing files, startup settings, dependency metadata and Git configuration unchanged

#### Scenario: Import an existing gRPC service
- **WHEN** a developer runs `fastsprout boot new inventory --proto stock.proto`
- **THEN** Boot SHALL package the generated service with a gRPC listener and tests
- **AND** the service SHALL retain its original package, service name and RPC method names for unary and server-streaming calls
- **AND** Boot SHALL reject client streaming, duplicate Python names and simultaneous OpenAPI and Protobuf inputs before writing files

#### Scenario: Create a REST module from a local OpenAPI contract
- **WHEN** a developer runs `fastsprout boot new inventory --openapi openapi.json`
- **THEN** Boot SHALL generate an installable module with REST actions, schemas, tests and a Network boot declaration
- **AND** unimplemented operations SHALL return HTTP 501 after request validation
- **AND** Boot SHALL reject external schema references, conflicting names and unsupported operations before creating the destination

#### Scenario: Generate a gRPC client from a selected Boot mode
- **WHEN** a developer runs `fastsprout boot generate grpc` for a mode with one gRPC listener
- **THEN** Boot SHALL emit a versioned Protobuf file and typed Python messages and stubs for each selected module with gRPC actions
- **AND** generation SHALL leave listeners, console commands and sibling interfaces stopped
- **AND** module dependencies SHALL stay out of request messages

#### Scenario: Discover and call gRPC actions
- **WHEN** a client inspects the server through gRPC reflection
- **THEN** the service and method descriptors SHALL match the generated contract
- **AND** generator actions SHALL return a server stream while single results use unary responses
- **AND** a native-only Network SHALL run without opening an HTTP listener

#### Scenario: Check an existing Protobuf contract
- **WHEN** a developer runs the generator with `--check`
- **THEN** it SHALL compare the selected declarations with the saved contracts without writing files
- **AND** missing contracts, changed field numbers or types, removed fields or methods and incompatible method signatures SHALL fail the check
- **AND** adding or reordering fields SHALL preserve the existing field numbers
- **AND** removing a saved package or removing or renumbering an enum value SHALL fail the check

#### Scenario: Preserve collection presence in generated gRPC messages
- **WHEN** a caller omits a collection field with a default in a generated request
- **THEN** the action SHALL receive the schema default without marking the field as supplied
- **AND** an explicitly present empty collection SHALL remain empty and count as supplied
- **AND** required collections and imported Protobuf fields SHALL retain their wire representation

#### Scenario: Run Messaging with Network
- **WHEN** Boot selects a module for both Messaging and Network
- **THEN** both groups SHALL share the module activation and its event bus
- **AND** Boot SHALL register handlers before starting brokers and accepting requests
- **AND** a failed start SHALL close brokers already opened
- **AND** shutdown SHALL wait for in-flight handlers before closing brokers and releasing modules

#### Scenario: Reject conflicting Network bindings
- **WHEN** two HTTP prefixes overlap outside the root fallback or two listeners claim the same port
- **THEN** Network rejects the configuration before activating modules
- **AND** Gunicorn rejects multiple workers or a conflicting HTTP port when a native listener is present

#### Scenario: Choose a console interface
- **WHEN** Boot runs a Console group with no arguments and both input and output attached to a terminal
- **THEN** it starts only TUI, including any configured view
- **AND** arguments, help or redirected input or output select only CLI
- **AND** each run resolves its interfaces before module activation and rejects competing terminal owners
- **AND** standalone CLI and TUI declarations remain supported

#### Scenario: Start a directly declared Boot
- **WHEN** the application exports a configured `Boot` instance
- **THEN** the CLI starts it using its import path without requiring a mode name or a mapping
- **AND** REST workers load the same declaration without a mode name
- **AND** supplying a mode for the direct declaration reports an error

#### Scenario: An application changes the import search path
- **WHEN** an application removes the temporary project path or adds a distinct entry equal to it while it runs
- **THEN** CLI cleanup removes only its own entry if it still exists and preserves the application's changes

#### Scenario: Select a configured execution mode
- **WHEN** the application exports a mapping of execution mode names to configured `Boot` instances
- **THEN** the CLI selects the import path and mode from options or the `FASTSPROUT_BOOT_APPLICATION` and `FASTSPROUT_BOOT_MODE` environment variables
- **AND** a missing mode produces a configuration error

#### Scenario: Configure the REST server
- **WHEN** a mode contains `Boot(Network(api), modules=(catalog,))`
- **THEN** the CLI starts Gunicorn using `FASTSPROUT_REST_BIND` and `FASTSPROUT_REST_WORKERS` or explicitly supplied server settings
- **AND** an optional `before_start` callback runs once before Gunicorn starts
- **AND** `REST(configure=...)` can configure native routes and application lifespan in each worker

#### Scenario: Business code receives only module settings
- **WHEN** Boot loads settings for an execution mode and activates a module
- **THEN** the module's business code receives its own settings through the module's dependencies
- **AND** it does not depend on the execution mode or its settings

#### Scenario: Run installed modules as a monolith
- **WHEN** the application declares modules A and B and the user selects REST mode
- **THEN** Boot loads their declarations, resolves installed dependencies and activates each module once per Boot activation
- **AND** REST exposes eligible public facade actions and starts the server without an application-specific forwarding app
- **AND** module code does not need to know the selected interface or command

#### Scenario: Run multiple interfaces together
- **WHEN** supported interfaces select the same module in one Boot
- **THEN** they share its activation and receive the appropriate capabilities
- **AND** Boot coordinates their execution and shutdown

#### Scenario: Run a single module in another process
- **WHEN** the application declaration for a separate process contains only A
- **THEN** the same declaration and facade can run without changing A's business code
- **AND** this does not claim that cross-process B-to-A calls are already implemented

#### Scenario: Run startup and shutdown with server workers
- **WHEN** the REST server starts and stops its workers
- **THEN** each worker opens and closes its own module activation and application lifespan
- **AND** FastAPI-native startup and shutdown hooks remain usable
- **AND** work required exactly once before all workers has a separate explicit execution point

### Requirement: Installed module distribution metadata
Boot SHALL retain the installed distribution metadata associated with each module facade. Inline modules without an installed distribution SHALL have no distribution metadata.

#### Scenario: An installed module is discovered
- **WHEN** Boot discovers an installed module facade
- **THEN** its distribution metadata is available to module composition

#### Scenario: A local module has no installed distribution
- **WHEN** Boot discovers an inline module without an installed entry point
- **THEN** the module has no distribution metadata
