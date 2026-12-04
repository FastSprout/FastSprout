## Why

An action group that stores one of its own bound actions remains alive after all external references are dropped.

## What Changes

- Allow unreachable groups and their actions to be collected.
- Preserve stable per-instance bound actions, including for slotted groups.

## Capabilities

### New Capabilities

- `bound-action-lifetime`: bound action identity and garbage collection.

### Modified Capabilities

None.

## Impact

Changes the internal bound-action cache without changing public action APIs.
