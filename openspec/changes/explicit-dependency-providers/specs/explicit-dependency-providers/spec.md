## ADDED Requirements

### Requirement: Explicit dependency providers are selected by presence

Dependency resolution SHALL use an explicitly declared callable provider regardless of its truth value, and SHALL use the annotated provider only when no explicit provider is supplied.

#### Scenario: An explicit provider evaluates to false
- **WHEN** a callable object whose truth value is false is declared as a dependency provider
- **THEN** synchronous and asynchronous resolution invoke that object
- **AND** they do not substitute the dependency annotation

#### Scenario: A module facade uses a false-valued provider
- **WHEN** a module facade uses a false-valued provider that requests module settings
- **THEN** the provider receives the owning module's settings
