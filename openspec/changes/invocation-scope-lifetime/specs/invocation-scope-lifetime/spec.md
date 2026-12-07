## ADDED Requirements

### Requirement: Inherited invocation state expires with its owner

An action started after the invocation from which its task inherited context has ended SHALL use a fresh dependency cache and resource scope. Nested calls in the same task SHALL continue to share the active invocation state.

#### Scenario: An asynchronous child starts after its parent action
- **WHEN** a child task starts an action after its parent action has closed
- **THEN** it resolves new dependency values and closes its own resources
- **AND** it does not reuse the parent's closed resource stack or cached values

#### Scenario: Late children execute concurrently
- **WHEN** two child tasks start actions concurrently after their parent action has closed
- **THEN** each action uses and closes its own dependency resources

#### Scenario: A late child requests an invocation context
- **WHEN** a child action starts after the parent action and requests the same context type
- **THEN** it receives a fresh context value instead of the parent's expired value

#### Scenario: A provider starts a late child
- **WHEN** a context provider starts a task that calls an action after the provider's invocation ends
- **THEN** the action resolves a fresh context value without a circular dependency error

#### Scenario: A late child is cancelled
- **WHEN** a late child action is cancelled while holding a dependency resource
- **THEN** the resource receives cancellation and closes
- **AND** cancellation reaches the caller

#### Scenario: The parent fails or is cancelled
- **WHEN** a child action starts after its parent action fails or is cancelled
- **THEN** it uses a fresh dependency cache and resource scope
- **AND** both the parent's resources and the child's resources close

#### Scenario: A task outlives a synchronous invocation
- **WHEN** a task created during a synchronous invocation starts another action after that invocation closes
- **THEN** the action resolves its own dependency values

#### Scenario: Concurrent actions acquire uncached resources
- **WHEN** concurrent actions in one invocation resolve an async resource with `use_cache=False`
- **THEN** acquisition does not wait on a lock for sharing a cached result
- **AND** each acquired resource closes at the exit of the invocation that opened it
- **AND** cached calls in the same task continue to reuse one acquisition

#### Scenario: An inherited context retains a closed invocation
- **WHEN** an invocation ends while an inherited context still exists
- **THEN** that context releases its reference to the invocation's cached values
- **AND** any dependency resolution already using the cache retains its entries

#### Scenario: An acquisition finishes after its invocation closes
- **WHEN** an async dependency in a child task finishes opening after its invocation closes
- **THEN** the action receives a FastSprout error instead of the resource
- **AND** the dependency closes in the task that acquired it

#### Scenario: An in-flight dependency reaches acquisition after shutdown
- **WHEN** asynchronous prerequisite resolution resumes after its invocation or module's resource scope has closed
- **THEN** a synchronous or asynchronous yield dependency is not opened and the caller receives a FastSprout error
- **AND** a new invocation can still open and close its own dependencies

#### Scenario: An in-flight child requests a previously cached resource after shutdown
- **WHEN** a child resumes dependency injection after the invocation has finished cleaning up
- **THEN** it cannot receive a cached resource that the invocation already closed
- **AND** requests before shutdown can continue to share the open resource

#### Scenario: An invocation is still cleaning up other resources
- **WHEN** a provider's cached yield resource finishes closing while the invocation is still open for cleanup
- **THEN** a later request cannot receive that cached resource
- **AND** requests before that resource closes still share it, including its own cleanup action

#### Scenario: A yield dependency has no invocation scope
- **WHEN** a caller resolves a yield dependency without an active asynchronous resource scope
- **THEN** the dependency does not open and the error is both a FastSprout error and a RuntimeError
