## ADDED Requirements

### Requirement: Dependency cycle errors identify the provider

FastSprout SHALL report a cyclic dependency as a FastSproutError compatible with RuntimeError and identify the provider instead of its numeric identity.

#### Scenario: An override creates a provider cycle
- **WHEN** synchronous or asynchronous dependency resolution encounters a recursive provider override
- **THEN** resolution fails before invoking the provider
- **AND** the error is both a FastSproutError and a RuntimeError
- **AND** the diagnostic identifies the recursive provider

#### Scenario: A provider object has a sensitive representation
- **WHEN** a recursive callable object has a representation containing private configuration
- **THEN** the diagnostic identifies its type without including the representation
