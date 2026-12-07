## Why

Module discovery currently raises a Python attribute error when an installed distribution with a module entry point has no name, even if it is unrelated to the selected modules.

## What Changes

Ignore unrelated nameless module distributions. Report a missing name as a framework error before activation when the distribution owns a selected or required module.

## Capabilities

### New Capabilities

- `distribution-metadata-name`: diagnostic for unnamed module distributions.

### Modified Capabilities

None.

## Impact

Boot discovery and its error diagnostics; no public API changes.
