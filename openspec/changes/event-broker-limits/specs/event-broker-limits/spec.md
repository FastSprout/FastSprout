## ADDED Requirements

### Requirement: Brokers retain bounded completed event history

Brokers SHALL retain the latest 1,000 completed events by default and permit a nonnegative limit, session retention, or unlimited retention. A zero limit SHALL disable completed-event retention. Active events SHALL remain available until completion. Session retention SHALL be cleared when the broker stops.

#### Scenario: History reaches its limit
- **WHEN** a completed event exceeds the configured history limit
- **THEN** the oldest completed event is removed from broker history
- **AND** events that are still active remain available

#### Scenario: A broker stops while events are pending
- **WHEN** the broker stops with unfinished events
- **THEN** it cancels pending delivery and applies the configured retention policy

#### Scenario: An event has no local subscribers
- **WHEN** a transport broker publishes an event without matching local handlers
- **THEN** the event is completed after publication and subject to the same history limit

### Requirement: Queue delivery may limit concurrency

The local queue broker SHALL accept an optional semaphore controlling concurrent event deliveries.

#### Scenario: The semaphore has no available permit
- **WHEN** a queued event awaits delivery
- **THEN** it waits until a permit is available
- **AND** stopping the broker releases permits held by cancelled deliveries

#### Scenario: A retracted queued event is submitted again
- **WHEN** the same event is resubmitted before its old queue entry is processed
- **THEN** stopping the broker releases all delivery permits
