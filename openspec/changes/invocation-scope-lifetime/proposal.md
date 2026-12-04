## Why

A task can inherit an invocation's cache and resource stack, outlive that invocation, and then reuse closed resources or leave newly acquired resources unclosed.

## What Changes

- Treat inherited invocation state as inactive after its owning invocation ends.
- Give later action calls their own cache and resource scope.
- Preserve nested sharing while the owning invocation is active.

## Capabilities

### New Capabilities

- `invocation-scope-lifetime`: lifetime of inherited dependency caches and resources.

### Modified Capabilities

None.

## Impact

Changes internal dependency scope lifetimes without adding public configuration.
