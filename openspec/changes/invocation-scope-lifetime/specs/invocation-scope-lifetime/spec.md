## ADDED Requirements

### Requirement: Inherited invocation state expires with its owner

An action started after the invocation from which its task inherited context has ended SHALL use a fresh dependency cache and resource scope. Nested calls while that invocation remains active SHALL continue to share its state.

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
