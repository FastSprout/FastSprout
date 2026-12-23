## ADDED Requirements

### Requirement: Coverage distinguishes Boot declarations from implementations

Coverage SHALL exclude the empty Bootable.run and Hostable.get protocol bodies
while continuing to measure concrete implementations against the existing threshold.

#### Scenario: Protocol coverage
- **WHEN** coverage reports on Boot protocols
- **THEN** the two ellipsis-only declaration bodies are not counted as executable behavior
- **AND** concrete Boot and host implementations remain subject to coverage

#### Scenario: Runtime error paths
- **WHEN** a facade is requested from an inactive host or is unavailable on an active host
- **THEN** the host raises a FastSproutError identifying that facade

#### Scenario: An inactive module is closed
- **WHEN** a caller closes a module that is not active
- **THEN** it raises RuntimeError with a diagnostic
