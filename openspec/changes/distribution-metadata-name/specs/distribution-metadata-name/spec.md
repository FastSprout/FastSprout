## ADDED Requirements

### Requirement: Selected and required modules have distribution names

Boot SHALL report a selected or required module whose distribution has a missing or empty name as a FastSprout error before activating modules. An unrelated distribution with a valid module entry point and a missing or empty name SHALL NOT block startup.

#### Scenario: A selected or required module distribution has no name
- **WHEN** a selected or required module distribution has a missing or empty Name field
- **THEN** Boot raises a FastSprout error identifying the affected facade or requirement
- **AND** no module is activated

#### Scenario: An unrelated module distribution has no name
- **WHEN** an unrelated distribution with a valid module entry point has a missing or empty Name field
- **THEN** it does not prevent module discovery or activation

#### Scenario: An unnamed distribution also exposes a required facade
- **WHEN** a required facade is exposed by both a named and an unnamed distribution
- **THEN** Boot raises a FastSprout error before activating modules

#### Scenario: An unnamed distribution takes precedence over a named copy
- **WHEN** standard distribution lookup finds a nameless required module before a named copy
- **THEN** Boot raises a FastSprout error before activating modules

#### Scenario: An unrelated distribution has no module entry point
- **WHEN** a nameless distribution has no module entry point
- **THEN** its name does not prevent module discovery
