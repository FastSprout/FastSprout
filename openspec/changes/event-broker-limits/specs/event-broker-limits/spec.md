## ADDED Requirements

### Requirement: Queue delivery may limit concurrency

The local queue broker SHALL accept an optional semaphore controlling concurrent event deliveries.

#### Scenario: The semaphore has no available permit
- **WHEN** a queued event awaits delivery
- **THEN** it waits until a permit is available
- **AND** stopping the broker releases permits held by cancelled deliveries
