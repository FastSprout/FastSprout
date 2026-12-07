## Purpose

Keep context provider cycle detection within the invocation that owns the context.

## ADDED Requirements

### Requirement: Scope context provider cycle detection to an invocation
Synchronous and asynchronous context providers SHALL resolve independently for each invocation, while recursive resolution of the same context type within one invocation SHALL raise a FastSproutError that remains compatible with RuntimeError handlers.

#### Scenario: An action crosses module boundaries within a request
- **WHEN** an action supplies a context value and invokes actions owned by other modules
- **THEN** those actions can read the same context value by identity
- **AND** concurrent invocations have independent context values and cleanup

#### Scenario: A context provider starts a module
- **WHEN** a provider starts a module whose constructor requests the same context type in its isolated invocation
- **THEN** the module resolves its own provider and the original provider completes with its own value

#### Scenario: Concurrent invocations start independent hosts
- **WHEN** two invocations resolve the same context type and each provider starts a nested Boot host
- **THEN** each host resolves its own startup provider without a false cycle
- **AND** concurrent readers share the value in their own outer invocation only

#### Scenario: A provider recursively requests its own context
- **WHEN** a synchronous or asynchronous context provider requests the same context type again within the same invocation
- **THEN** resolution fails as a circular dependency instead of recursing indefinitely or waiting on its own lock
- **AND** a nested `Context()` request reports the cycle even without its own provider

#### Scenario: A provider awaits a task that requests its context
- **WHEN** an asynchronous provider awaits a child task that requests the context being resolved
- **THEN** resolution fails as a circular dependency instead of deadlocking

#### Scenario: A task retries after its parent provider fails
- **WHEN** a provider spawns a task and then fails or is cancelled before producing a context value
- **THEN** that task can retry the same context type after the first resolution has ended

#### Scenario: Concurrent callers share an invocation
- **WHEN** concurrent callers request the same context type in one invocation
- **THEN** they receive the same provider result without a false cycle error

#### Scenario: An independent caller retries a cancelled provider
- **WHEN** one caller is cancelled while another caller in the same invocation waits for the same context type
- **THEN** the waiting caller can resolve the provider and complete

#### Scenario: Concurrent requests call a module dependency
- **WHEN** concurrent requests on independent hosts call an action in one installed module that calls its dependency's action, including actions in groups
- **THEN** each nested call receives its own request's context object
- **AND** request resources close once without leaking into other requests or hosts
- **AND** requests after a host restart receive fresh context objects

#### Scenario: A grouped module action fails or is cancelled
- **WHEN** a module action calls a dependency's action group and then fails or is cancelled
- **THEN** its context resource closes exactly once with the original error
- **AND** an independent request can complete with its own context

### Requirement: Context configuration failures use framework errors
Context failures detected by FastSprout SHALL raise FastSproutError while remaining compatible with existing Python exception handlers.

#### Scenario: An invalid context request
- **WHEN** a request occurs outside an invocation, has no value or provider, or resolves an incompatible value
- **THEN** its error is also a RuntimeError, LookupError, or TypeError respectively
- **AND** an incompatible value error names both expected and actual types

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
