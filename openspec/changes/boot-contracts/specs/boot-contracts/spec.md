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
