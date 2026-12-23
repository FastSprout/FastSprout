## Why

An awaited child task can acquire a yield dependency whose cleanup must run before that task exits. Running cleanup later in the parent can fail even if it uses the child's ContextVar context.

## What Changes

- Close yield dependencies opened by a child action in that task before the action returns.
- Share resource-free cached dependencies and request context with an active parent. Keep child-opened resources and resource-dependent values in the child.
- Deliver child errors and cancellation to child resources. Later parent failures do not reach resources that already closed.

## Capabilities

### New Capabilities

- `child-task-resource-context`: context-preserving cleanup for resources opened by awaited child tasks.

### Modified Capabilities

None.

## Impact

Changes the internal dependency resource scope. Public APIs and module declarations remain unchanged.
