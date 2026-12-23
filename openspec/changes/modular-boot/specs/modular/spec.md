# Modular public API

## Purpose

Define installable module boundaries and typed public APIs that remain usable independently of local implementations and deployment topology.

## ADDED Requirements

### Requirement: Declarative module identity
A shared module declaration SHALL own its optional settings and MAY expose a facade for use by other modules. Construction and imports SHALL remain free of implicit settings construction and service startup. A facade's identity SHALL use its class; package name and version SHALL come from distribution metadata. A module without a facade SHALL still support its own interface-declared actions.

#### Scenario: Inspect a declaration without activation
- **WHEN** a consumer reads a module declaration's facade, optional settings, or help
- **THEN** inspection creates no settings instance, service, resource, or adapter
- **AND** the declaration does not require duplicate distribution or version fields

#### Scenario: Adapters select a module carrying its own configuration definition
- **WHEN** adapters include a module carrying its optional settings instance
- **THEN** settings definition and module-local configuration stay with that module
- **AND** callers need no separate settings argument or aggregate configuration collection on Boot or the adapters

### Requirement: Optional module-owned configuration
Module SHALL accept Module(Facade, settings) with a settings instance, settings class, or None. It SHALL retain the exact supplied instance or class; a class SHALL be instantiated at activation. Moduleable.settings SHALL expose S | type[S] | None, without settings_factory or create_settings.

#### Scenario: A module receives explicit settings
- **WHEN** a caller passes a validated settings instance constructed with required values
- **THEN** the module retains that exact instance and its concrete type
- **AND** another declaration can receive a different instance without global environment mutation

#### Scenario: Generic module activation remains typed
- **WHEN** typed code activates a module whose settings may be a class or an instance
- **THEN** mypy and Pyright accept the activation and preserve the facade type

#### Scenario: An example runs one module directly
- **WHEN** the standalone example opens its module with explicit settings
- **THEN** the native action exposed through the facade receives the settings without a Boot adapter or a separate operation binding
- **AND** the example runs with just the Modular extra

### Requirement: Module-owned native provider configuration
Module and Moduleable SHALL expose an optional configure(injector: DependencyInjector) -> None callback. It SHALL configure native dependency_providers without another registration mechanism. Declaring or inspecting the module SHALL NOT invoke it; runtime activation SHALL execute it on the module's own injector after binding its optional settings instance.

#### Scenario: Register public group and use-case implementations
- **WHEN** local activation configures the module's native injector
- **THEN** its public group/use-case contracts resolve to the configured implementations with that module's settings
- **AND** another module's injector retains its own configuration

### Requirement: Public capabilities retain native types
A facade SHALL expose selected native action groups, data services, and individual use cases together with their public domain types. Public action and group fields SHALL be declared in the facade's type annotations, or in the return annotation of a read-only property. It SHALL preserve arguments and results without requiring each group method to be redeclared as a facade operation.

#### Scenario: An action is implemented as a facade method
- **WHEN** a facade declares a business action as its own method
- **THEN** module activation rejects the facade with a FastSprout error
- **AND** the module boundary linter reports statically detectable cases
- **AND** a separately implemented action exposed as a facade field remains valid

#### Scenario: Resolve a declared facade field
- **WHEN** a facade declares a public dependency field with a type annotation, with or without `Depends()`
- **THEN** module activation resolves the field using the module's injector and settings
- **AND** an existing field value is preserved

#### Scenario: Consumer uses a group and a use case
- **WHEN** a consumer calls a public service method and a public use case with their declared schemas
- **THEN** both type checkers preserve their argument and result types
- **AND** incompatible payloads are rejected without generated clients or stubs
- **AND** the facade declares the public action and group fields through type annotations

#### Scenario: An installed module calls another module's pricing group
- **WHEN** Service B's individual quote action calls Service A's public pricing group
- **THEN** the group calculates the price with A's settings and shares the request context
- **AND** the consumer can use both capabilities with their public types without importing the pricing implementation

#### Scenario: A facade field uses a type-only contract
- **WHEN** a public group field is annotated with a contract imported only for type checking
- **THEN** module activation and calls to the group do not require that contract at runtime

#### Scenario: A read-only property exposes a group
- **WHEN** a facade exposes an action group through a typed read-only property
- **THEN** the group uses its module's settings and cannot be re-exported by another module
- **AND** the same rules apply when the property is inherited

#### Scenario: An inherited field annotation names a property
- **WHEN** a `Facade` subclass overrides an inherited field annotation with a property or an uncached cached property
- **THEN** activation does not evaluate that property
- **AND** an already cached group keeps its identity, module settings, and lifecycle
- **AND** the property's dependency lookups use the owning module and restore the caller's context
- **AND** inherited, replaced, and shadowed properties follow the current class definition without invoking metaclass attribute hooks

#### Scenario: An unread private group belongs to its active module
- **WHEN** a facade stores a weak-referenceable native action group privately during construction
- **THEN** its module owns the group before a property or another caller reads it
- **AND** another module cannot re-export that group as its own
- **AND** activation does not evaluate the property's getter
- **AND** a saved group rejects calls after the owning module closes
- **AND** failed activation releases newly acquired group ownership

#### Scenario: A structural facade property exposes a stored class action
- **WHEN** a structural facade returns a class action stored privately on its instance through a property
- **THEN** the action retains its identity and uses its module's settings
- **AND** activation does not evaluate the property
- **AND** a saved action rejects calls after the module closes before resolving dependencies

#### Scenario: A property creates its group on access
- **WHEN** a typed read-only property on a `Facade` subclass creates an action group each time it is accessed
- **THEN** calls through each returned group use the owning module's settings
- **AND** saved groups cannot be called after that module closes
- **AND** accessing the property preserves the returned group's identity
- **AND** activation does not evaluate unrelated properties

#### Scenario: A closed facade property resolves a dependency during its read
- **WHEN** reading a property on a closed facade resolves an ambient dependency while another module is active
- **THEN** it raises a FastSprout error instead of using the other module's settings
- **AND** the caller's context is restored and properties that need no dependencies remain readable

#### Scenario: A structural facade property constructs an action or service
- **WHEN** a structurally typed facade passed to `Module` constructs a class action or action group directly in a property
- **THEN** the linter reports the declaration when the facade and capability are statically identifiable
- **AND** it follows unambiguous local aliases of the constructed capability
- **AND** it checks reachable branches of a conditional return and assignment expressions
- **AND** it follows a plain synchronous factory when all its explicit returns construct an action or group
- **AND** it recognizes standard static and class methods called on their class
- **AND** it leaves other decorated, asynchronous, generator, and mixed-result factories unresolved
- **AND** a property returning an existing group remains valid
- **AND** it does not guess reassigned or cyclic names
- **AND** it checks a statically identifiable configuration that only registers unrelated providers
- **AND** it leaves configurations that may replace the facade and facades with an unknown metaclass unresolved

#### Scenario: A structural facade property exposes a class-shared action
- **WHEN** a property on a structural facade returns a statically identifiable action or service constructed as a class attribute
- **THEN** the linter reports that the capability is shared between facade instances
- **AND** it checks a statically identifiable configuration that only registers unrelated providers
- **AND** an instance override, configuration that may replace the facade, unknown facade metaclass, or dynamically resolved attribute is left unresolved

#### Scenario: A structural facade property returns a shared function action
- **WHEN** a property on a structural facade returns a statically identifiable module-level function action
- **THEN** the linter reports that the action lacks per-facade ownership
- **AND** it follows unambiguous aliases and leaves unknown decorators, configurations that may replace the facade, and unknown facade metaclasses unresolved
- **AND** a property on a `Facade` subclass remains valid

#### Scenario: Structural facades expose the same function action as a class field
- **WHEN** independent structural facades expose the same function action as a class field
- **THEN** each action call uses its owning module's settings
- **AND** a saved action rejects calls after its module closes
- **AND** another module cannot re-export the bound action as its own

#### Scenario: A structural facade stores a function action on its instance
- **WHEN** an annotated structural facade field stores a standalone function action
- **THEN** calls use that facade's module settings and reject calls after shutdown
- **AND** failed activation keeps its providers through resource cleanup and restores the original field
- **AND** an action saved during failed activation rejects later calls
- **AND** the facade does not need to support weak references
- **AND** a field that cannot be assigned reports a FastSprout error

#### Scenario: An optional constructor parameter uses a type-only contract
- **WHEN** a facade constructor has an unused optional parameter whose type is imported only for type checking
- **THEN** module activation uses its default without requiring that type at runtime
- **AND** declared constructor dependencies still resolve from the module's settings

#### Scenario: An unavailable type alias hides a dependency marker
- **WHEN** an optional-looking constructor parameter refers to a type-only alias for `Annotated` with a dependency marker
- **THEN** dependency resolution does not silently use the default in place of that dependency

### Requirement: Action groups belong to one module
A module SHALL NOT expose another module's action group as its own capability. The module boundary linter SHALL report detectable violations, and runtime activation SHALL reject attempts to expose a group already owned by another active module as its own with a FastSprout error. Calling a dependency's group through the dependency's own public facade SHALL remain supported.

#### Scenario: A group contains another public action group
- **WHEN** a module binds an action group containing a stored public nested group
- **THEN** direct Python calls to the nested group use the owning module's settings, including without an interface adapter
- **AND** the nested group retains its identity and rejects calls after the module closes
- **AND** another module cannot expose it as its own, and failed activation releases newly acquired groups

#### Scenario: A group contains a class action
- **WHEN** a module binds an action group containing a stored public class-action instance
- **THEN** the action retains its identity, uses the owning module's settings, and rejects calls after the module closes
- **AND** another module cannot expose that action as its own

#### Scenario: A service property returns a nested capability
- **WHEN** a module-owned service returns an action group or class action from a property or cached property
- **THEN** the getter resolves dependencies using the service's module
- **AND** the returned object keeps its identity and uses that module's settings
- **AND** an object already owned by another module is rejected on access
- **AND** saved actions reject calls after shutdown without resolving new dependencies
- **AND** module activation does not evaluate the property

#### Scenario: A group receives a nested capability as a dependency
- **WHEN** an action group uses `Depends()` to receive another group or class action
- **THEN** calls use the owning module's settings and saved capabilities reject calls after shutdown
- **AND** a dependency that would expose another module's owned capability raises a FastSprout error
- **AND** a private dependency may call another module's capability without taking ownership of it
- **AND** ordinary non-action dependencies keep their existing behavior

#### Scenario: A consumer exposes its dependency's group
- **WHEN** module B exposes a group owned by module A as a group of B
- **THEN** the linter reports the invalid module boundary when the declaration is statically detectable
- **AND** runtime activation rejects the shared group rather than assigning it to B

#### Scenario: An installed facade entry point aliases its defining class
- **WHEN** an annotated public consumer field is directly assigned a native action group from a typed dependency facade
- **AND** the dependency's entry point aliases the facade from another source module
- **THEN** the linter identifies the assignment from source without loading the entry point

#### Scenario: A typed property returns a dependency's action or group
- **WHEN** a public property directly returns an action or group from a dependency stored by the facade's constructor
- **THEN** the linter reports the return when the typed dependency and foreign capability are identifiable from source
- **AND** the same check applies to `functools.cached_property`
- **AND** the return can be inferred without an explicit return annotation
- **AND** the linter follows unambiguous local aliases returned by the property
- **AND** it checks reachable conditional values without duplicating a diagnostic
- **AND** a call through the dependency's facade remains valid

#### Scenario: A typed property partially applies a dependency's action
- **WHEN** a public property returns a standard `functools.partial` of an action already owned by a dependency
- **THEN** reading the property raises a FastSprout ownership error
- **AND** callers can still use the original action through the dependency's facade

#### Scenario: An annotated field re-exports a capability from a stored dependency
- **WHEN** a facade stores a typed dependency in its constructor and assigns that dependency's action or group to one of its own annotated public fields
- **THEN** the linter reports the public assignment
- **AND** assigning the result of a normal call through the dependency's facade remains valid

#### Scenario: An export retrieves a dependency's capability by a literal name
- **WHEN** an annotated field or property re-exports a native capability using the built-in `getattr` with a literal attribute name
- **THEN** the linter reports the same ownership violation as for direct attribute access
- **AND** reading a non-capability value remains valid

#### Scenario: An export saves a bound method from a dependency's native group
- **WHEN** an annotated field or property re-exports a statically identifiable bound action from a dependency's native action group
- **THEN** the linter reports the invalid export
- **AND** calling the method through that group or reading a non-action member remains valid

#### Scenario: An export aliases a native service
- **WHEN** a module exposes a dependency's `Service` or `DataS` object or a statically identifiable bound action from it
- **THEN** the linter reports the invalid export, including inherited native actions that can be resolved from source
- **AND** calling the same action through the dependency's facade remains valid

#### Scenario: A dependency exposes its group through a property
- **WHEN** a consumer directly assigns a dependency's property to an annotated public field
- **THEN** the linter reports the assignment if the property is statically known to return a native action group
- **AND** reading ordinary property values remains valid

#### Scenario: An action group aliases a foreign owned action
- **WHEN** a module exposes an action group that declares or assigns another module's bound function action or owned class action instance to a public member before activation
- **THEN** the framework rejects the re-export and identifies the group's member
- **AND** callers can still use the original action through the owning module's facade

#### Scenario: An unannotated facade field aliases a foreign action
- **WHEN** a facade exposes another module's owned action as an unannotated public class field
- **THEN** activation rejects the re-export and identifies the field
- **AND** the original action remains available through its owning facade

#### Scenario: An action group stores a foreign capability in a public slot
- **WHEN** an action group stores a foreign bound action or already-owned group in a public field, including a Python slot
- **THEN** activation rejects the re-export without evaluating property getters or changing the foreign capability's owner

#### Scenario: An action is declared through the actions module
- **WHEN** a dependency declares an action or group with the qualified FastSprout action decorator
- **THEN** the linter still reports a consumer that directly re-exports the capability
- **AND** constructing a separate group or calling the dependency's group through its own facade remains valid

#### Scenario: Facade activation fails while binding groups
- **WHEN** a later facade field cannot be bound during activation or its lookup is cancelled
- **THEN** groups first bound by that failed activation remain available for a later valid activation
- **AND** this holds when multiple fields refer to the same group
- **AND** groups owned by an already active module keep their original ownership

#### Scenario: Modules expose distinct instances of one group class
- **WHEN** modules A and B each expose their own instance of the same action group class
- **THEN** the ownership check accepts both instances
- **AND** calls to each group use its own module's settings

#### Scenario: A consumer calls its dependency's facade
- **WHEN** a B action calls an A action through A's public facade
- **THEN** the call remains valid and A's action uses A's settings

#### Scenario: An annotated facade field exposes a slotted group
- **WHEN** an action-group decorator receives a class without weak-reference support
- **THEN** it returns a weak-referenceable subclass without a manual lifecycle declaration
- **AND** instances retain the decorated class type and remain instances of the original class
- **AND** the same ownership rules apply
- **AND** an already weak-referenceable class retains its original identity

### Requirement: Structural contracts and standard help
Public module and facade protocols SHALL support compatible implementations without FastSprout inheritance or a mandated facade constructor. Public API help SHALL be available through standard help() and __help__(), without an additional __docs__() contract or mandatory descriptive business operation.

#### Scenario: Independent facade satisfies the contract
- **WHEN** an independently defined facade provides the required public capability and help contract
- **THEN** type checking accepts it without a framework base class or operation registry
- **AND** help describes its public API without activating the module

#### Scenario: An existing facade names an unloaded namespace
- **WHEN** a caller requests help from a facade whose defining namespace is not loaded
- **THEN** help documents the class without importing the namespace

#### Scenario: A facade exposes a typed action group
- **WHEN** a facade exposes a separately implemented action group through a public protocol
- **THEN** mypy and basedpyright check consumers against that protocol

### Requirement: Explicit facade exports define dependency access
Module consumers SHALL use only explicitly exported contracts, schemas, constants, enums, events, services, actions, errors, and utilities. The boundary SHALL also apply in TYPE_CHECKING and SHALL be enforceable for flat files and nested packages with source-location diagnostics.

#### Scenario: A facade path does not make every symbol public
- **WHEN** a consumer imports a non-exported symbol or another module's implementation, including for typing only
- **THEN** the module's import check rejects the dependency and identifies its source
- **AND** valid imports of explicitly exported symbols remain accepted

#### Scenario: An installed facade omits its export declaration
- **WHEN** a public facade has no assigned `__all__`, including when it only has a type annotation
- **THEN** the linter reports the missing declaration on the facade
- **AND** direct imports, wildcard imports, and qualified accesses cannot treat its names as public

#### Scenario: A consumer accesses a facade through its module
- **WHEN** a consumer accesses a symbol through the full facade module path or an import alias, including under TYPE_CHECKING
- **THEN** the linter accepts explicit exports and reports symbols not exposed by the facade
- **AND** ordinary standard-library module access remains valid

#### Scenario: An independent consumer checks its module boundaries
- **WHEN** a generated project runs its import checks with an installed FastSprout wheel
- **THEN** import-linter checks the dependency paths and the wheel's Pylint plugin checks actual facade exports and statically identifiable action re-exports
- **AND** ordinary calls through the provider's public facade remain valid

#### Scenario: Metadata damage leaves the public facade entry readable
- **WHEN** an installed distribution has malformed entry metadata alongside a readable public facade entry
- **THEN** the linter checks imports against that facade and reports non-exported names at their source location

#### Scenario: An internal package exports a symbol locally
- **WHEN** a module imports another module's internal package directly, using either `import` or `from ... import`
- **THEN** the linter reports the boundary violation at the import
- **AND** the internal package's own `__all__` does not make that symbol part of the public facade

#### Scenario: An import names a private submodule through a facade package
- **WHEN** a consumer names a private submodule in a `from` import from another module's public facade package, including under TYPE_CHECKING
- **THEN** the linter reports the private submodule at the import
- **AND** an exported facade symbol remains valid when a private file has the same name

#### Scenario: An exported utility works with explicit inputs
- **WHEN** a consumer imports a pure utility through the provider's facade
- **THEN** it can call that function with explicit inputs before module or adapter activation

#### Scenario: A consumer uses public pricing and quote types
- **WHEN** a caller handles a quote using constants, rejection reasons and events imported through the modules' facades
- **THEN** the pricing utility accepts the public minimum quantity and rejections expose a typed reason
- **AND** a prepared quote can be carried in a native event with its payload and identity preserved

#### Scenario: Separate distributions share an import namespace
- **WHEN** installed or editable modules use the same import namespace
- **THEN** the linter identifies ownership from each distribution's installed file records or editable source location
- **AND** imports from the dependency's facade and the consumer's own implementation remain available

### Requirement: Standard package resolution and optional runtimes
Modules SHALL be separate Python distributions using ordinary version constraints, compatible Python ranges, and typing metadata. A consumer SHALL depend on the provider's base package; the host SHALL select runtime extras. Extras SHALL select dependencies rather than different source artifacts.

#### Scenario: Example projects use local development sources
- **WHEN** a local FastSprout dependency changes its package metadata
- **THEN** each example project's lockfile reflects that metadata
- **AND** its import checks resolve without fetching a Git dependency

#### Scenario: Consumer installation does not activate the provider runtime
- **WHEN** B depends on A's public package and B's runtime extra is installed
- **THEN** B's own runtime dependencies are installed and B's implementation can be imported
- **AND** B does not automatically force installation of A's runtime extra
- **AND** A's public facade imports without local SQL, events, or transport implementations

#### Scenario: Example wheels and test dependencies
- **WHEN** the standalone example distributions are built and their tests are run
- **THEN** each wheel includes its package's `py.typed` marker
- **AND** the tests use the Boot API without installing the scaffold tools

#### Scenario: Declared package versions conflict
- **WHEN** the chosen Python version, module dependencies, or extras have incompatible requirements
- **THEN** the standard resolver reports the conflict instead of silently using an undeclared local package
- **AND** local source overrides are explicit development configuration

#### Scenario: An editable source overrides a declared version
- **WHEN** an example's local source override installs a version outside a declared dependency range
- **THEN** the example's CI checks the installed package metadata with `uv pip check` and fails the quality job

### Requirement: Public compatibility extends across processes
Module compatibility SHALL cover public schemas, events, enums, service/action contracts, and errors. Runtime integration SHALL detect incompatible deployed providers before executing an incompatible request; local package resolution alone SHALL NOT establish remote compatibility.

#### Scenario: Deployed provider has an incompatible public contract
- **WHEN** a consumer selects a deployed provider whose contract is incompatible with the required API
- **THEN** execution is rejected with a public compatibility failure
- **AND** no private implementation import or separate contracts distribution is required

### Requirement: The same module artifact supports both deployment modes
A module's complete source and distribution SHALL remain unchanged when moving from a monolith to a separate process. Host configuration and provider bindings SHALL select execution location; business code SHALL NOT inspect deployment mode or start its dependencies.

#### Scenario: Installed module moves to a second process
- **WHEN** the same module artifact is run locally and then in a separate process before 1.0.0
- **THEN** the actual B -> A business flow succeeds with unchanged business code
- **AND** public input, result, error, and context behavior remain compatible

### Requirement: Module-owned settings are available to module capabilities
A module SHALL own its settings independently of deployment mode, Boot CLI, and interface selection. `Module(Facade, Settings)` SHALL construct the settings class at each activation, and `Module(Facade, settings)` SHALL use the supplied instance. Required fields SHALL be validated at activation.

#### Scenario: An action and services access the same module settings
- **WHEN** an active module exposes an action, a Service and a CRUD DataS that request its settings through the existing dependency mechanism
- **THEN** each receives the settings belonging to that module activation without deployment-specific code or per-method settings plumbing
- **AND** an explicit settings instance supplied for a test takes precedence over default construction

#### Scenario: Required settings are missing
- **WHEN** a module's settings require values that are unavailable at activation
- **THEN** activation fails with a useful validation error instead of silently constructing invalid settings
- **AND** the error identifies invalid fields and their validation codes without including input values
- **AND** importing or inspecting its declaration does not require the values

#### Scenario: Settings contain invalid mapping entries
- **WHEN** a settings value or an unknown dotenv key fails validation
- **THEN** the error reports the validation code and a declared top-level field or alias when available
- **AND** it does not include mapping keys, unexpected dotenv keys, or input values

#### Scenario: A settings source cannot be read
- **WHEN** a module's environment or another settings source fails to decode its configuration
- **THEN** activation reports a FastSprout error compatible with the original settings-source error type
- **AND** the error identifies the settings class without exposing source values or source error details

#### Scenario: The deployment topology changes
- **WHEN** the same module is selected in a modular monolith or deployed separately
- **THEN** its business code and facade contract do not need deployment-mode branches
- **AND** remote communication requires a separately implemented provider and is not implied by selecting a module
