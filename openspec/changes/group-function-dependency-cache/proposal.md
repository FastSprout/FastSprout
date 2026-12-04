## Why

Repeated references to a function action on the same group currently create different providers, causing duplicate execution inside one invocation.

## What Changes

- Reuse the bound action for the same group and dependency configuration.
- Keep separate group instances and changed configurations independent.
- Preserve collection of unreachable groups and actions, including slotted groups.

## Capabilities

### New Capabilities

- `group-function-dependency-cache`: per-instance identity for function actions exposed by groups.

### Modified Capabilities

None.

## Impact

Changes internal action binding; existing action and group APIs remain the same.
