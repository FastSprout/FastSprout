## Why

A cyclic dependency error does not identify the modules that form the cycle.

## What Changes

Report the cycle using each facade's fully qualified Python name, before activating modules.

## Capabilities

### New Capabilities

- `module-cycle-diagnostics`: Identify the module dependency cycle in the framework error.

## Impact

Only the error message changes; dependency discovery and activation remain unchanged.
