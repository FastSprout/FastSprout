## ADDED Requirements

### Requirement: Invalid dependency metadata
Boot SHALL report an invalid dependency requirement in an installed module's metadata as a FastSprout error identifying the distribution and invalid requirement, before activating any modules.

#### Scenario: An installed module declares an invalid requirement
- **WHEN** a selected or required module's dependency metadata contains a malformed requirement
- **THEN** Boot raises a FastSprout error identifying the distribution and requirement
- **AND** no module is activated
