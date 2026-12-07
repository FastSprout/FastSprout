# Boot contracts

## Purpose

Allow explicit adapter/module composition and typed facade access through implementation-independent contracts before a concrete Boot runtime is introduced.

## ADDED Requirements

### Requirement: Variadic adapter module selection contract
Adapter contracts SHALL expose `include(*modules)` for explicit interface selection. They SHALL accept one declaration or an unpacked collection of different compatible module declarations while retaining precise module contracts. Selection SHALL require no concrete module subclass or runtime activation.

#### Scenario: Select an unpacked collection of module declarations
- **WHEN** a consumer passes compatible catalog and orders declarations individually or through an unpacked tuple
- **THEN** mypy and basedpyright accept the adapter selections
- **AND** non-module arguments are rejected

### Requirement: Structural adapter composition contract
Bootable SHALL accept *adapters: Adapterable at construction. Adapterable SHALL expose read-only modules: Sequence[Moduleable[Facadeable, BaseSettings]], include(*modules), and async __call__(host: Hostable) -> None. These structural contracts SHALL require no framework inheritance or fixed transport registry.

#### Scenario: An independent adapter participates in composition
- **WHEN** an independent adapter provides the required module selection and asynchronous execution capabilities
- **THEN** type checking accepts it alongside other compatible adapters
- **AND** incompatible execution or module-selection contracts are rejected

### Requirement: One public module selection path
Public module inclusion SHALL belong to adapter contracts. Boot SHALL obtain those selections through constructor-time adapter composition and SHALL NOT expose a separate include method for modules or settings overrides.

#### Scenario: Boot has no second module inclusion API
- **WHEN** a consumer calls include on a value typed as Bootable
- **THEN** mypy and basedpyright reject the call
- **AND** adapter.include remains the public module selection operation

### Requirement: Settings belong to the module
Moduleable[F, S].settings SHALL expose the owning module's optional settings instance as S | None. Boot construction and adapter inclusion SHALL NOT accept separate module-settings arguments or require settings to be forwarded through a global collection, facade-keyed mapping, or configuration protocol.

#### Scenario: Include modules carrying their own settings declaration
- **WHEN** a consumer includes modules with different settings instances or no settings and composes their adapters through Boot
- **THEN** mypy and basedpyright preserve each module's declared settings type
- **AND** Boot construction accepts adapters without a settings argument
- **AND** adding a separate settings argument to Boot construction or adapter inclusion is rejected

### Requirement: Optional module settings instance
Module SHALL accept Module(Facade, settings) with settings: S | None = None. It SHALL retain the supplied instance unchanged or store None when settings are omitted. Module construction, inspection, and inclusion SHALL NOT construct settings. Module and Moduleable SHALL NOT expose settings_factory or create_settings.

#### Scenario: Settings require constructor arguments
- **WHEN** a consumer passes a validated settings instance constructed with required arguments to Module(Facade, settings)
- **THEN** Module.settings is that exact instance with its supplied values
- **AND** mypy and basedpyright retain its concrete optional type and reject a settings class or an incompatible instance

#### Scenario: A module needs no settings
- **WHEN** a consumer constructs Module(Facade) or Module(Facade, None)
- **THEN** Module.settings is None without creating or validating settings
- **AND** the facade type and settings type remain known to both type checkers

#### Scenario: Independent module declarations own their settings
- **WHEN** two declarations receive different settings instances for the same facade
- **THEN** each declaration retains its own supplied instance without a global settings lookup

### Requirement: Module-owned dependency configuration declaration
Module SHALL accept keyword-only configure: Callable[[DependencyInjector], None] | None = None. Moduleable SHALL expose the same optional callback as a read-only property. Declaration and help SHALL NOT invoke it. Bindings SHALL use the existing native injector without an operation registry or another registration API.

#### Scenario: Declare configuration without starting dependencies
- **WHEN** a module declares a configuration callback and its help is inspected
- **THEN** that callback remains available without being invoked
- **AND** omitting it retains None

#### Scenario: Configure native groups and use cases independently
- **WHEN** each module declaration's callback configures its own native injector with the public group/use-case providers and that declaration's explicit settings are bound
- **THEN** native DI constructs the typed facade and preserves group/use-case calls and their distinct settings values
- **AND** no settings argument is added to Boot or adapters
- **AND** both type checkers accept a callback receiving DependencyInjector and reject an incompatible callback parameter

### Requirement: Parameterless asynchronous lifecycle contract
`Bootable` SHALL expose async run() -> None with no adapter argument after construction-time composition. This SHALL be the single lifecycle entry point, without build/start variants, transport-specific Boot methods, or arbitrary adapter-result aggregation. The superseded generic run(adapter) contract SHALL NOT remain a second supported public entry point.

#### Scenario: Run the previously configured composition
- **WHEN** a consumer awaits run without arguments on a structurally compatible Boot implementation
- **THEN** both type checkers accept the call
- **AND** successful lifecycle completion is typed as None
- **AND** passing an adapter to run is rejected

### Requirement: Minimal typed host contract
`Hostable` SHALL expose read-only `active: bool` and `get[F: Facadeable](facade: type[F]) -> F`. It SHALL not require lifecycle methods or inheritance from a concrete host, and facade access SHALL retain public member types.

#### Scenario: An adapter uses an independent host implementation
- **WHEN** a structurally compatible host exposes activity and typed facade retrieval
- **THEN** both type checkers accept it without startup/shutdown or context-manager methods
- **AND** consumers retain concrete facade/member types while non-facade requests are rejected

### Requirement: Contracts are publicly importable without a Boot implementation
The public Boot package SHALL explicitly export Adapterable, Bootable, and Hostable without importing a Boot runtime, concrete transport, or generation tooling. Protocols SHALL remain independent of their implementation package.

#### Scenario: Consumer imports only the public contracts
- **WHEN** a consumer imports Adapterable, Bootable, and Hostable from fastsprout.boot
- **THEN** no Boot implementation package is loaded
- **AND** the public contract contains no concrete Boot or Host implementation

#### Scenario: An application imports the concrete Boot runtime
- **WHEN** an application imports `Boot` from `fastsprout.boot`
- **THEN** it gets the typed implementation of `Boot(*adapters)` and `await boot.run()`
- **AND** importing it does not load the CLI, scaffolding or transport adapters
