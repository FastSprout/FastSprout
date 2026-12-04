## Why

Constructing a facade fails when its unrelated public field annotations contain types imported only for type checking. Postponed constructor annotations also need to resolve against the constructor's own namespace.

## What Changes

Resolve annotations for the class call's parameters without evaluating unrelated class fields or return annotations. Keep dependency resolution and public APIs unchanged.

## Capabilities

### New Capabilities

- `constructor-dependency-typing`: Resolve class constructor dependency annotations independently of unrelated class attributes.

## Impact

The dependency injector and its class-provider tests; no new dependencies or public configuration.
