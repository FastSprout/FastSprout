# Proposal

## Why

Closing an inactive module currently raises a built-in error that cannot be handled through FastSprout's exception base.

## What Changes

- Raise a framework error that remains compatible with existing RuntimeError handlers.

## Capabilities

### New Capabilities

- `inactive-module-error`: Error handling when a module is not active in the current context.

### Modified Capabilities

None.

## Impact

Module context management and its tests.
