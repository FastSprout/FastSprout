## Why

An awaited child task can acquire an invocation resource whose cleanup runs after the child returns. Closing that resource in the parent's context can make a ContextVar token impossible to reset and replace the original result or error.

## What Changes

- Close synchronous and asynchronous yield dependencies in the task context that acquired them when cleanup crosses task contexts.
- Preserve the original cleanup order, exceptions, suppression and cancellation.
- Keep the separate active-child lifetime problem open.

## Capabilities

### New Capabilities

- `child-task-resource-context`: context-preserving cleanup for resources opened by awaited child tasks.

### Modified Capabilities

None.

## Impact

Changes the internal dependency resource scope. Public APIs and module declarations remain unchanged.
