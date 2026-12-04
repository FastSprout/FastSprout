## Why

Boot protocol declarations contain ellipsis-only bodies that cannot provide
runtime behavior, but the coverage gate counts them as untested code.

## What Changes

Exclude the two declaration bodies from coverage without excluding executable
implementations or changing the coverage threshold. Exercise unavailable host
facades and an inactive module through their runtime error paths.

## Capabilities

### New Capabilities

- `boot-protocol-coverage`: Accurate coverage for Boot protocol declarations.

### Modified Capabilities

None.
