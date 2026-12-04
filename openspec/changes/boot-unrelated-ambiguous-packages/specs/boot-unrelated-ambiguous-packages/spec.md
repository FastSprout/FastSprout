## ADDED Requirements

### Requirement: Scope package ambiguity to the selected graph
Boot SHALL reject an installed distribution with multiple module entry points when a selected module or its dependency requires it. An unrelated ambiguous distribution SHALL NOT prevent activation of the selected graph.

#### Scenario: An unrelated distribution has multiple entry points
- **WHEN** a selected module does not depend on an installed distribution with multiple module entry points
- **THEN** Boot can activate the selected module

#### Scenario: A selected or required distribution has multiple entry points
- **WHEN** a selected module or its dependency belongs to a distribution with multiple module entry points
- **THEN** Boot raises a FastSprout error before activating modules

#### Scenario: An automatically selected implementation is ambiguous
- **WHEN** a required module has multiple matching implementation entry points
- **THEN** Boot raises a FastSprout error before activating modules
- **AND** an explicit module declaration does not use or validate those implementation entries
