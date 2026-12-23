## Why

Opening the same module twice in one context constructs duplicate facades and resources.

## What Changes

Reject repeated entry during startup, active use, and cleanup. Allow a new activation after closure and independent activations in separate contexts.

## Capabilities

### Modified Capabilities

- `local-module-activation`: Restrict each module to one activation per context.

## Impact

Nested entry of the same Module now raises FastSproutError. Independent contexts retain separate activations.
