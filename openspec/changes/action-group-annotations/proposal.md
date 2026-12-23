## Why

Decorating an action group resolves every field annotation, so an unrelated type available only to static checkers prevents the group from loading.

## What Changes

- Resolve only implicit dependency field types needed for provider selection.
- Preserve inherited and Annotated dependency fields and report missing types as framework errors.

## Capabilities

### New Capabilities

- `action-group-annotations`: resolution of dependency field types during group decoration.

### Modified Capabilities

None.

## Impact

Changes action-group decoration without changing public group or dependency APIs.
