## Why

Starting a separate FastSprout module should yield a working package with the same facade and development checks as the examples.

## What Changes

- Add the optional Boot Typer generator with Python, layer and package dependency selection.
- Generate native Git hooks and CI checks by default, with documentation opt-in.

## Capabilities

### New Capabilities

- `boot-module-scaffold`: Generate typed, independently installable module packages.

### Modified Capabilities

None.

## Impact

Adds the FastSprout Boot CLI extra, bundled module template, and optional MkDocs settings exporter. Runtime imports do not load these tools.
