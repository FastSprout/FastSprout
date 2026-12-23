# Proposal

## Why

Callable instances such as ordinary mutable dataclasses cannot currently be used as dependency providers: resolution fails when internal caches or provider sets hash them. This also prevents module-local providers from receiving their own settings.

## What Changes

- Resolve callable providers regardless of their hashability, including when registered as the implementation of a hashable contract.
- Preserve existing cache behavior and keep distinct equal unhashable instances independent.
- Retain the existing provider and override dictionaries, including Python's requirement that their keys be hashable.

## Capabilities

### New Capabilities

- `callable-dependency-providers`: Resolution and caching of callable dependency instances.

### Modified Capabilities

None.

## Impact

Native dependency resolution, action dependency binding, module construction, and their tests. No new public API or dependency is required.
