## Why

Invalid dependency declarations, asynchronous providers used in synchronous calls, and ambiguous chunk replacements raise bare TypeError, bypassing FastSprout error handling.

## What Changes

- Raise a framework error that remains compatible with TypeError for these dependency failures, including invalid chunk replacement targets.
- Preserve the existing diagnostic messages and close rejected coroutines.

## Capabilities

### New Capabilities

- `dependency-type-errors`: framework-compatible errors for invalid dependency providers.

### Modified Capabilities

None.

## Impact

Dependency injection errors gain a shared framework type without changing existing TypeError handlers.
