## Why

An explicitly supplied callable provider is ignored when the object evaluates as false, so dependency resolution may use the annotation instead.

## What Changes

Use the explicit provider whenever one is supplied, regardless of its truth value. Fall back to the annotation only when no provider was supplied.

## Capabilities

### New Capabilities

- `explicit-dependency-providers`: selection of explicitly declared dependency providers.

### Modified Capabilities

None.

## Impact

Dependency provider selection becomes correct for callable objects with false truth values; the declaration API remains unchanged.
