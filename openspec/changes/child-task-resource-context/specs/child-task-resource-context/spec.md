## ADDED Requirements

### Requirement: Close child-task resources in their acquisition context

The dependency resource scope SHALL close a yield dependency in the task context where it was acquired, even if an awaited child has finished before the parent closes the shared scope.

#### Scenario: An awaited child opens a context-local resource
- **WHEN** an awaited child acquires a synchronous or asynchronous resource that sets a ContextVar token
- **THEN** cleanup can reset that token in the acquisition context
- **AND** the parent's context remains unchanged

#### Scenario: The parent fails or is cancelled after the child returns
- **WHEN** the shared scope closes after the parent raises an error or is cancelled
- **THEN** the resource receives the original exception in its acquisition context
- **AND** the exception reaches the caller unless the resource legitimately suppresses it

#### Scenario: Cleanup raises while handling a failure
- **WHEN** a child-owned resource raises during cleanup of a failed parent
- **THEN** the cleanup error retains the original failure as its context

#### Scenario: Resource is acquired and closed in one task context
- **WHEN** acquisition and cleanup use the same task context
- **THEN** cleanup stays in the current task

#### Scenario: An awaited child opens a task-bound resource
- **WHEN** a resource requires cleanup in the same asyncio task that acquired it
- **THEN** cleanup succeeds without transferring its exit to another task

#### Scenario: Parent reuses a dependency resolved by a child
- **WHEN** a parent requests a dependency previously resolved by an awaited child
- **THEN** the parent can reuse the cached resource while the shared scope is open
- **AND** a task that starts after the shared scope closes opens a fresh resource
