## ADDED Requirements

### Requirement: Dependency cycle diagnostic
Boot SHALL identify the facade classes forming a module dependency cycle in the FastSprout error before activating any module.

#### Scenario: Two modules depend on each other
- **WHEN** two installed modules depend on each other
- **THEN** the error names both facade classes with their Python module names
- **AND** no module resources are opened

#### Scenario: A cycle contains three or more modules
- **WHEN** a selected module depends on a cycle of installed modules
- **THEN** each arrow in the error points from a module to its dependency
- **AND** the error excludes selected modules outside the cycle
