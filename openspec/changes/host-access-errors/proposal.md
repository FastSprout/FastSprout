## Why

The host contract promises RuntimeError for unavailable facades, but Boot currently raises only FastSproutError.

## What Changes

Make host access failures compatible with both exception types without changing the existing diagnostics.

## Capabilities

### New Capabilities

- `host-access-errors`: framework and RuntimeError compatibility for unavailable host facades.

### Modified Capabilities

None.

## Impact

Boot host error handling; adapter and module APIs stay unchanged.
