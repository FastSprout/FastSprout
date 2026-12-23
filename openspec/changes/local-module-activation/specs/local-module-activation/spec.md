## ADDED Requirements

### Requirement: Local facade lifetime
Entering a Module SHALL yield its typed facade with dependencies resolved using a fresh injector, the supplied settings when present, and the optional configuration callback. Construction SHALL leave global registrations unchanged. Exiting or failing to enter SHALL release acquired constructor resources.

#### Scenario: Multiple entries
- **WHEN** the same module is entered in nested or concurrent contexts
- **THEN** each entry constructs its own facade and closes its own resources

#### Scenario: Startup fails
- **WHEN** construction raises after acquiring a resource
- **THEN** the resource is released and the error propagates

#### Scenario: An action starts a module
- **WHEN** an action starts a module directly or through Boot
- **THEN** module configuration and constructor dependencies do not receive the action's arguments
- **AND** the caller's dependency bindings are restored when control returns

#### Scenario: Startup reads a declared facade field
- **WHEN** a module exposes its native group through an explicitly declared facade field
- **THEN** field lookup runs with that module's settings, including when a descriptor supplies the group
- **AND** if lookup fails, any ownership acquired during that lookup is rolled back

#### Scenario: Settings extend the declared configuration type
- **WHEN** a module receives a settings subclass and a dependency requests one of its settings base types
- **THEN** the dependency receives the supplied settings instance
- **AND** an explicitly configured provider can override that base type

#### Scenario: Supplied settings have an incompatible type
- **WHEN** a module is activated with settings that are neither a BaseSettings instance nor None
- **THEN** activation raises a FastSprout error identifying the expected and actual types
- **AND** the module's configuration callback and facade construction do not run
- **AND** Boot closes resources of modules already activated during the failed run

#### Scenario: Supplied configuration callback is invalid
- **WHEN** an explicitly selected or directly opened module has a non-callable configuration callback
- **THEN** activation raises a FastSprout error identifying the expected callable and the actual type
- **AND** the module's facade is not constructed

#### Scenario: Supplied configuration callback returns an awaitable
- **WHEN** a module's configuration callback returns an awaitable instead of completing configuration synchronously
- **THEN** activation raises a FastSprout error identifying the incompatible return type before constructing the facade
- **AND** it closes any returned coroutine without running it

#### Scenario: An action method is invoked through its module's facade
- **WHEN** a caller invokes a native action method on an active facade, including from another module's action
- **THEN** dependencies for the method resolve from the facade's own activation
- **AND** a method saved during activation fails when invoked after its module closes

#### Scenario: Facades expose the same native function declaration
- **WHEN** a caller takes a public native function action from an active facade
- **THEN** the action resolves dependencies through that facade's owning activation
- **AND** another facade can expose the same declaration with independent settings
- **AND** a saved action fails when its owning activation closes

#### Scenario: Public native action groups retain their owning activation
- **WHEN** a caller uses a native group from a facade's declared public field
- **THEN** its methods and function actions resolve dependencies in the group's own module, including calls from other modules
- **AND** previously obtained actions raise a framework error after that module closes

#### Scenario: A module exposes an already owned group
- **WHEN** a second facade declares a public field containing another module's group instance
- **THEN** activation raises a framework error without changing the existing ownership
- **AND** other groups from the failed activation can still be used by a later activation

#### Scenario: A facade attempts to republish another module's bound action
- **WHEN** a declared public facade field contains another activation's native action, directly or through functools.partial
- **THEN** module activation rejects the field with a framework error
- **AND** the same action can still be invoked directly through its owning facade or used as a dependency

#### Scenario: A facade declares an individual class action
- **WHEN** a module exposes a class action in a declared public field or typed facade property
- **THEN** calls and dependency resolution use that module's settings without replacing the action instance
- **AND** a different facade or group cannot publish the same action instance
- **AND** saved actions cannot run after the owning activation closes

#### Scenario: A bound action is used as a dependency
- **WHEN** another module injects an action saved from an active facade, directly or through `functools.partial`
- **THEN** the action resolves through its owning module and cannot be replaced by a consumer override
- **AND** resolution fails after the owning activation closes

#### Scenario: A native group republishes another module's bound action
- **WHEN** a declared public group contains another activation's native action as a public member
- **THEN** module activation rejects the group member with a framework error
- **AND** active validation does not execute unrelated group properties

#### Scenario: A public group member republishes an already owned group
- **WHEN** a native group holds another activation's group in a public field, including a slot
- **THEN** activation rejects the field and retains the original group's ownership
- **AND** private storage and calls through the owning module remain valid

#### Scenario: A group alias gains a foreign owner after it was saved
- **WHEN** a module exposes an alias to an unowned action and that action later becomes owned by another active module
- **THEN** calling or injecting the saved group alias fails without changing its ownership
- **AND** the original action remains callable through its own module

#### Scenario: A typed Facade property exposes a native group
- **WHEN** a caller reads a typed public property on an active Facade and it returns a native group
- **THEN** the group retains its identity and resolves actions in the owning activation
- **AND** a group already owned by another activation is rejected on access
- **AND** module activation does not evaluate property getters

#### Scenario: A facade declares an unrelated deferred type
- **WHEN** a module activates a facade whose unrelated deferred field refers to a type unavailable at runtime
- **THEN** the module binds its annotated native action groups to their owning settings without evaluating that field

#### Scenario: A structural facade has native action descriptors
- **WHEN** a weak-referenceable structural facade declares or inherits a native action method, including a method on a structural action group
- **THEN** direct and injected calls use its activation without needing to subclass Facade
- **AND** saved actions cannot be called after the activation closes

#### Scenario: An action method is injected into another module
- **WHEN** a module uses another module's bound facade method as a dependency, directly or through a standard partial
- **THEN** the method's own dependencies are resolved in its owning activation before the method runs
- **AND** the consumer's other dependencies continue to use its own activation

#### Scenario: An upstream resource closes after control returns to the consumer
- **WHEN** a module action opens a yield dependency while called from a different module's action
- **THEN** deferred cleanup uses the upstream module's configuration
- **AND** the original request error or cancellation reaches cleanup unchanged

#### Scenario: An active facade method is resolved through its class
- **WHEN** a module uses its own facade method as a class-declared action dependency
- **THEN** the action uses the active facade during invocation and resource cleanup
- **AND** the factory that constructed the facade is not invoked again

#### Scenario: Suspended stream cleanup fails during adapter shutdown
- **WHEN** a module closes a suspended stream after an adapter error
- **AND** the stream cleanup raises a different error
- **THEN** the cleanup error propagates with the original shutdown error in its exception chain

#### Scenario: An action receiver cannot be bound to its activation
- **WHEN** a structural facade has native actions but ownership cannot be established
- **THEN** activation raises a framework error before returning the facade
- **AND** no native action runs with settings from outside its module
