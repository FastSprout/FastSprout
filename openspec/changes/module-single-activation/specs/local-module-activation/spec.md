## ADDED Requirements

### Requirement: Single module activation per context
A module facade SHALL NOT be activated again in an active context, including during startup or cleanup, even through a different Module declaration of that facade.

#### Scenario: Repeated entry in an active context
- **WHEN** a caller enters the same Module while it is starting, active, or closing in that context
- **THEN** a FastSprout error identifies the facade before a second facade or resources are created

#### Scenario: Independent or subsequent entries
- **WHEN** the same Module is entered in independent contexts or after its activation has closed
- **THEN** each entry constructs its own facade and closes its own resources

#### Scenario: An independent host is cancelled
- **WHEN** two Boot runs activate the same facade with different settings and unhashable providers
- **AND** one run is cancelled
- **THEN** its resources close without interrupting the other run
- **AND** the other run retains its own settings and closes its resources on completion

#### Scenario: Another declaration has different settings
- **WHEN** a caller tries to enter a second declaration of an active facade with different settings
- **THEN** its provider configuration is not run and the active facade keeps its original settings
- **AND** the second declaration can be entered after the first closes

#### Scenario: Boot needs an already active dependency
- **WHEN** Boot selects an installed consumer whose dependency is already active in the context
- **THEN** Boot raises a FastSprout error before activating the dependency again or starting the consumer
- **AND** the original dependency remains active until its owning context closes

#### Scenario: An inherited context outlives the module
- **WHEN** a task inherits a module context and tries to close it after the activation has finished
- **THEN** a FastSprout error reports that the module is inactive
- **AND** its resources are not closed again

#### Scenario: Startup fails
- **WHEN** construction raises after acquiring a resource
- **THEN** the resource is released and the error propagates
- **AND** the failed activation does not prevent a later entry
