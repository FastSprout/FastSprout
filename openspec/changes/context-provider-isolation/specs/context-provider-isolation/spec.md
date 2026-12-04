## Purpose

Describe context providers with the types supported by dependency resolution.

## ADDED Requirements

### Requirement: Type context providers consistently with their runtime
The context marker and dependency resolution protocol SHALL accept providers returning a schema, an awaitable schema, or a synchronous or asynchronous generator yielding a schema, while preserving structural compatibility with existing synchronous resolver implementations.

#### Scenario: An asynchronous schema provider is declared
- **WHEN** a context marker is created with an asynchronous schema provider
- **THEN** both supported type checkers accept the marker and its resolver protocol
- **AND** they reject a provider returning a non-schema value

#### Scenario: A context provider owns a resource
- **WHEN** a synchronous or asynchronous generator provides a context value to an action
- **THEN** both supported type checkers accept the provider
- **AND** the dependency resource remains open during the action and closes when the action ends

#### Scenario: An action fails or is cancelled
- **WHEN** an action using a context resource fails or is cancelled
- **THEN** the resource receives the original error during cleanup
- **AND** the error reaches the caller

#### Scenario: Module startup fails after opening a context resource
- **WHEN** a module constructor fails after its context provider opens a resource
- **THEN** the resource receives the startup error and closes
- **AND** the same error reaches the caller
