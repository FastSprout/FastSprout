# Transactional publication and durable event delivery

## Context

FST-73 concerns explicit application events. FST-71 concerns delivery after restart. Preserve existing DataR change events and immediate EventBus publication.

FST-73 linked [bubus](https://github.com/browser-use/bubus) as a reference.

## Decisions

Let the owning data transaction determine commit and rollback. Persist durable messages with the application write. Dispatch committed messages through the events interface. Decide the declaration syntax with the architecture checks before adding a decorator.

## Risks and verification

Simulate a crash after a broker accepts a message but before dispatch is recorded. Reuse its identity on retry and test duplicate handling.
