## Why

Invalid action declarations raise a built-in error that cannot be handled as a FastSprout error.

## What Changes

- Report unsupported action declaration types as a FastSprout error that remains a TypeError.

## Capabilities

### New Capabilities

- `action-declaration-errors`: Diagnostics for invalid action declarations.

### Modified Capabilities

None.

## Impact

Action decoration and its error handling; no additional dependencies.
