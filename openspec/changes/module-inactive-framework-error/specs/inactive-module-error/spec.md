## ADDED Requirements

### Requirement: Inactive module error
Closing a module that is not active in the current context SHALL raise a FastSproutError that also remains a RuntimeError.

#### Scenario: An inactive module is closed
- **WHEN** a module is closed without an activation in the current context
- **THEN** callers can catch the failure as FastSproutError or RuntimeError

#### Scenario: An already closed module is closed again
- **WHEN** a module is closed after its activation has ended
- **THEN** it raises the same FastSproutError-compatible RuntimeError
