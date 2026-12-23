## ADDED Requirements

### Requirement: Close child-task resources in their acquisition context

An asynchronous invocation in a child task SHALL close the yield dependencies it opens before returning to its caller, in the same task and context that acquired them.

#### Scenario: An awaited child opens a context-local resource
- **WHEN** an awaited child action acquires a synchronous or asynchronous resource that sets a ContextVar token
- **THEN** cleanup resets that token in the acquisition context before the child action returns
- **AND** the parent's context remains unchanged

#### Scenario: An awaited child opens a task-bound resource
- **WHEN** a resource requires cleanup in the same task that acquired it
- **THEN** the child action enters and exits the resource in that task

#### Scenario: The parent fails or is cancelled after the child returns
- **WHEN** the parent raises an error or is cancelled after awaiting the child action
- **THEN** the failure reaches the parent caller without reopening or notifying the already-closed child resource

#### Scenario: A child fails or is cancelled before returning
- **WHEN** a child action fails or is cancelled while holding a resource
- **THEN** cleanup receives the failure or cancellation in the child's task
- **AND** a cleanup error retains the original failure as its context

#### Scenario: Parent and child resolve the same dependency
- **WHEN** the child requests a cached dependency already opened by an active parent
- **THEN** the child can reuse that dependency and the parent remains responsible for cleanup
- **AND** a resource first opened by the child is not cached in the parent


#### Scenario: Concurrent children request a resource-free dependency
- **WHEN** sibling actions request the same cached dependency without acquiring or using an invocation resource
- **THEN** they can reuse one resolution for the shared invocation
