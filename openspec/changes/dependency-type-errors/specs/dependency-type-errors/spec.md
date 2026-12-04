## ADDED Requirements

### Requirement: Dependency type failures use framework errors

Dependency configuration failures detected by FastSprout SHALL raise an error compatible with both FastSproutError and TypeError.

#### Scenario: An implicit dependency has no callable provider
- **WHEN** synchronous or asynchronous resolution encounters an implicit dependency with a non-callable annotation
- **THEN** it raises a framework error compatible with TypeError and preserves the existing diagnostic

#### Scenario: A synchronous invocation encounters an asynchronous provider
- **WHEN** synchronous resolution receives an awaitable from a provider
- **THEN** it closes a coroutine and raises a framework error compatible with TypeError and preserves the existing diagnostic

#### Scenario: A chunk replacement target is ambiguous
- **WHEN** a dependency returns a chunk and the invocation has zero or multiple chunk arguments
- **THEN** it raises a framework error compatible with TypeError and preserves the existing diagnostic
- **AND** it does not execute the guarded operation
