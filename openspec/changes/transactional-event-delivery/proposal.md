# Transactional publication and durable event delivery

## Why

Immediate publication can expose a write that later rolls back. An in-memory callback can lose a committed event when the process exits.

## What Changes

Let the owning data transaction determine commit and rollback. Persist durable messages with the application write. Dispatch committed messages through the events interface. Decide the declaration syntax with the architecture checks before adding a decorator.

## Capabilities

### New Capabilities

- `transactional-event-delivery` — Transactional publication and durable event delivery.

## Impact

FST-73 concerns explicit application events. FST-71 concerns delivery after restart. Preserve existing DataR change events and immediate EventBus publication.
