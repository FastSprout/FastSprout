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

### Requirement: Transport delivery preserves inherited event routing

Transport messages SHALL identify the event's type hierarchy so a receiver can dispatch using its most specific registered type.

#### Scenario: Parent and child routes arrive in either order
- **WHEN** a receiver subscribes to both a parent and a child event type
- **THEN** it dispatches the child event once to both matching handlers, regardless of route arrival order or history retention

#### Scenario: Only a parent type is registered
- **WHEN** a receiver subscribes to the parent of an incoming child event
- **THEN** it delivers the event to the parent handler

#### Scenario: A parent customizes transport decoding
- **WHEN** a parent event overrides `from_transport` with its existing two-argument signature
- **THEN** delivery uses the override without requiring a new argument

#### Scenario: The event inherits from multiple registered parents
- **WHEN** a receiver subscribes to both parent types but not their child type
- **THEN** both parent handlers receive the event once regardless of route arrival order
- **AND** each parent can reject extra fields while still receiving its own fields
