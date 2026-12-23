## Why

Resolving a yield dependency without an invocation scope raises a plain Python error, so callers cannot consistently catch framework configuration failures.

## What Changes

Report the missing resource scope as a FastSprout error while preserving RuntimeError compatibility and the existing diagnostic.

## Capabilities

### New Capabilities

- `dependency-scope-error`: report yield dependencies without a resource scope as framework errors.

### Modified Capabilities

None.

## Impact

Dependency resolution error handling; no declaration or lifecycle API changes.
