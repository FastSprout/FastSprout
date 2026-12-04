## ADDED Requirements

### Requirement: Invalid action declaration types

An invalid action declaration type SHALL raise an error that is both a FastSproutError and a TypeError.

#### Scenario: An unsupported callable is decorated
- **WHEN** an unsupported callable is passed to the action function adapter
- **THEN** the error identifies the required async function or class
- **AND** callers can catch it as either FastSproutError or TypeError
