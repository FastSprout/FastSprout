## ADDED Requirements

### Requirement: Stream scope isolation
Native dependency streams SHALL keep their scope out of the consumer while retaining resources until completion or closure.

#### Scenario: Consumer pauses after an element
- **WHEN** a native stream yields an element
- **THEN** its consumer retains its original dependency cache and resource scope

#### Scenario: Consumer throws an error
- **WHEN** an exception or cancellation is thrown into a suspended stream
- **THEN** its resources receive the error and are closed
