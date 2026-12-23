## Why

Cyclic provider errors escape FastSprout error handling and may identify a provider only by an internal numeric identity.

## What Changes

- Raise a FastSprout error compatible with RuntimeError for cyclic providers.
- Identify the provider in diagnostics for synchronous and asynchronous resolution.

## Capabilities

### New Capabilities

- `dependency-cycle-errors`: actionable framework errors for circular provider dependencies.

### Modified Capabilities

None.

## Impact

Dependency cycle diagnostics change; existing RuntimeError handlers continue to work.
