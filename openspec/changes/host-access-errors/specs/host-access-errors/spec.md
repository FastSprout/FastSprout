## ADDED Requirements

### Requirement: Unavailable host facades report compatible framework errors

An adapter requesting a facade from an inactive host or requesting an unavailable facade from an active host SHALL receive a FastSproutError compatible with RuntimeError.

#### Scenario: An inactive host is accessed
- **WHEN** an adapter requests a registered facade after its host becomes inactive
- **THEN** the host raises a FastSproutError and a RuntimeError identifying the facade

#### Scenario: An active host lacks the requested facade
- **WHEN** an adapter requests a facade that was not registered with its active host
- **THEN** the host raises a FastSproutError and a RuntimeError identifying the facade

#### Scenario: An active host exposes the requested facade
- **WHEN** an adapter requests a registered facade from its active host
- **THEN** the host returns that facade instance

#### Scenario: An adapter fails or is cancelled
- **WHEN** the Boot run fails or is cancelled after an adapter receives its host
- **THEN** the saved host is inactive once the run ends
- **AND** requesting a facade raises a FastSproutError compatible with RuntimeError
