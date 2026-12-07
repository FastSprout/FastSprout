## ADDED Requirements

### Requirement: Module providers during resource cleanup
Native actions called while closing a module's constructor resources SHALL use that module's configured providers and settings. Cleanup SHALL run with independent invocation state, restore the caller's provider scope, and forward the original exception to resources.

#### Scenario: An inherited provider scope outlives its module
- **WHEN** an inherited scope survives module cleanup
- **THEN** resolving through the scope raises a FastSprout error
- **AND** the scope's provider callback no longer holds the closed module's injector

#### Scenario: Constructor resource closes after failed startup
- **WHEN** a module constructor fails after acquiring a resource whose cleanup calls a native action
- **THEN** the resource receives the startup exception
- **AND** the cleanup action uses the module's settings

#### Scenario: A resource attempts to suppress a startup failure
- **WHEN** a resource acquired by a module suppresses an exception while that module is constructed
- **THEN** the startup failure propagates to the caller
- **AND** earlier resources receive the failure even if a later resource suppresses it

#### Scenario: A nested module closes during another module's startup
- **WHEN** a facade factory starts and closes another module
- **THEN** the inner module's cleanup action uses its own settings
- **AND** the factory continues with the enclosing module's providers

#### Scenario: Modules close concurrently
- **WHEN** constructor resources of different modules close concurrently
- **THEN** each cleanup action uses its own module's settings
- **AND** the caller's provider scope remains unchanged

#### Scenario: A resource handles an exception
- **WHEN** a module resource suppresses an exception raised inside a standalone Module body
- **THEN** its cleanup uses the module's providers and the exception stays suppressed

#### Scenario: Boot closes earlier modules after a failure
- **WHEN** a module resource suppresses a later module's startup failure or an adapter failure
- **THEN** Boot propagates that failure after closing its resources
- **AND** earlier modules and earlier resources in the same module receive the failure

#### Scenario: A module exits with grouped cancellation
- **WHEN** a module exits with an exception group containing cancellation
- **THEN** cleanup cannot suppress the group, even when cancellation is nested
- **AND** earlier resources receive the original group

#### Scenario: An active module is cancelled
- **WHEN** the task running a module is cancelled
- **THEN** cancellation reaches its resources and propagates to the caller
- **AND** a resource cannot suppress cancellation from earlier resources or the caller
- **AND** cleanup actions use the module's providers

#### Scenario: A cleanup action acquires a resource
- **WHEN** a module resource's cleanup calls an action with a resource dependency
- **THEN** the action's resource closes even if the action fails
- **AND** the caller's provider scope is restored

#### Scenario: An acquisition finishes after module shutdown
- **WHEN** a dependency started during module activation finishes acquiring after the module resource scope closes
- **THEN** its resource is closed in the acquiring task
- **AND** the dependency fails with a FastSprout error instead of delivering the closed resource
