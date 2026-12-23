## ADDED Requirements

### Requirement: Missing dependency resource scopes are framework errors

A yield dependency resolved without an invocation resource scope SHALL raise an error compatible with both FastSproutError and RuntimeError, retaining the existing diagnostic.

#### Scenario: An asynchronous resource has no owner
- **WHEN** an asynchronous yield dependency is resolved without an invocation scope
- **THEN** resolution raises a FastSprout error and a RuntimeError
- **AND** the error explains that an async invocation is required

#### Scenario: A synchronous resource has no owner
- **WHEN** a synchronous yield dependency is resolved without an invocation scope
- **THEN** resolution raises the same kind of error without entering the resource

#### Scenario: An injector resolves a yield dependency without an owner
- **WHEN** an injector resolves a synchronous or asynchronous yield provider outside an invocation scope
- **THEN** the same compatible error reaches the caller
- **AND** the provider is not entered

#### Scenario: An action group reads a synchronous resource field
- **WHEN** a module action or an active caller reads a group field backed by a synchronous yield provider inside an asynchronous invocation
- **THEN** the provider uses the group's module settings and closes with the invocation's outcome
- **AND** reading the field outside an asynchronous invocation raises a FastSprout error

#### Scenario: A synchronous injector resolves an asynchronous yield provider
- **WHEN** a synchronous dependency resolution calls an asynchronous yield provider
- **THEN** it raises a framework error instead of returning the unopened generator
