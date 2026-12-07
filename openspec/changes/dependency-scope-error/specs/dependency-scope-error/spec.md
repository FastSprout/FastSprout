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
