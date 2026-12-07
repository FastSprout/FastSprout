## ADDED Requirements

### Requirement: Stream scope isolation
Native dependency streams SHALL keep their scope out of the consumer while retaining resources until completion or closure.

#### Scenario: Consumer pauses after an element
- **WHEN** a native stream yields an element
- **THEN** its consumer retains its original dependency cache and resource scope

#### Scenario: Consumer throws an error
- **WHEN** an exception or cancellation is thrown into a suspended stream
- **AND** the error leaves the stream unhandled
- **THEN** its resources receive the error and are closed

#### Scenario: An async generator recovers from a consumer error
- **WHEN** the consumer throws an error into a dependency-managed async generator
- **THEN** the generator receives the error and may yield another value
- **AND** invocation resources remain active until the generator completes or closes

#### Scenario: Resource requires the same task
- **WHEN** a native stream opens a task-bound resource
- **THEN** it advances and closes that resource in the same task

#### Scenario: Consumer waits for the next element
- **WHEN** the consumer requests one element
- **THEN** the stream advances only as far as that element

#### Scenario: An action returns a partially consumed stream
- **WHEN** an action starts a native dependency stream and returns it
- **THEN** the action closes its own resources without closing the stream's resources
- **AND** the stream retains ordinary request context values, not context values derived from the caller's dependency resources
- **AND** a provider requested by the stream can open a fresh resource within the stream

#### Scenario: An adapter consumes a module's DataS query
- **WHEN** a module action starts a DataS query with its scoped DataR provider and returns the stream to an adapter
- **THEN** the adapter can continue reading with that provider after the action has returned
- **AND** the router closes on exhaustion, explicit close, or module shutdown
- **AND** reading a stream interrupted by module shutdown fails before accessing the closed router

#### Scenario: A consumer interrupts a transformed DataS query
- **WHEN** a consumer throws an exception or cancellation into a query stream, including mapped and joined results
- **THEN** the underlying source receives the failure inside its owning module
- **AND** each source closes with its own settings

#### Scenario: A consumer interrupts a DataS bulk stream
- **WHEN** a module bulk operation is consumed in chunks and the consumer closes the stream or throws an error
- **THEN** the active input and invocation resources close using the owning module's settings
- **AND** the consumer keeps its own invocation context between results

#### Scenario: An in-flight read is cancelled
- **WHEN** a consumer cancels its pending read
- **THEN** the consumer observes cancellation only after the stream worker releases its resources
- **AND** cancellation is preserved if the source catches it or finishes that read before cleanup

#### Scenario: A suspended stream handles the shutdown error
- **WHEN** a stream finishes after handling the failure that triggered shutdown
- **THEN** its resources are closed and Boot still reports the original failure

#### Scenario: An iterator does not support throwing an error into it
- **WHEN** a consumer throws an error into a stream backed by an async iterator with no generator error channel
- **THEN** the consumer receives the same error and a closeable iterator is closed
