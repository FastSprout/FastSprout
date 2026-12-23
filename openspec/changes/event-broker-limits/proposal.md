## Why

Completed event history grows without a bound, local queue deliveries have no optional concurrency limit, and inherited events can be dispatched incorrectly across transport routes.

## What Changes

- Retain the latest 1,000 completed events by default, with configurable retention.
- Allow an optional semaphore to limit concurrent local queue deliveries.
- Preserve the most specific registered event type across transport routes.

## Capabilities

### New Capabilities

- `event-broker-limits`: event retention, optional delivery limits, and inherited event routing.

### Modified Capabilities

None.

## Impact

Changes broker configuration, default completed-event retention, and transport message metadata. Older messages remain readable.
