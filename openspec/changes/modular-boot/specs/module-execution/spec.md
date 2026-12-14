# Module execution

## Purpose

Preserve typed business behavior, invocation context, and resource lifetimes across native action groups, individual use cases, and interchangeable application adapters.

## ADDED Requirements

### Requirement: Native capabilities share one execution model
Module execution SHALL reuse existing action, service, data, dependency, and context capabilities. Adapters SHALL call the same business logic without per-transport copies, duplicate operation contracts, a parallel dependency system, or an alternate context/cache mechanism.

#### Scenario: Two interfaces call the same business capability
- **WHEN** different adapters invoke one public service method or use case
- **THEN** they execute the same business implementation and preserve its declared inputs, results, and errors
- **AND** the module does not select the calling transport

### Requirement: Declarative interface bindings
Native actions SHALL support interface declarations such as `@rest`, `@mcp`, `@cli`, `@tui`, and `@event`. One action SHALL support several declarations while retaining its signature, schemas, help, and direct-call behavior. Declarations SHALL remain passive and SHALL NOT require concrete transport SDKs merely to be inspected.

#### Scenario: One action declares several interfaces
- **WHEN** an action declares REST, MCP, CLI, TUI, and event bindings
- **THEN** all declarations refer to the same typed action and preserve its input and result contracts
- **AND** importing or inspecting those declarations starts no interface and leaves optional transport implementations unloaded

### Requirement: Action groups inherit interface declarations
Interface declarations SHALL support function actions, classes decorated with `@action`, native services, and data services. A group declaration SHALL provide shared interface configuration; member declarations SHALL refine the selected member without requiring methods to be redeclared as facade operations.

#### Scenario: A group supplies defaults and a method refines its bindings
- **WHEN** an action group declares REST, MCP, CLI, and TUI interfaces and one method specifies a REST route and event subscription
- **THEN** the method retains the group's applicable configuration together with its own route and event binding
- **AND** native action wrapping and method binding preserve those declarations and the method's types

#### Scenario: An action is bound before another interface declaration is added
- **WHEN** an interface reads both the source action and an earlier bound callable
- **THEN** each explicit declaration is reported once, including a declaration added after binding
- **AND** two explicit uses of the same binding object are still reported separately

#### Scenario: A group annotation uses Python class scope
- **WHEN** a deferred method annotation resolves a name in its class
- **THEN** interface declaration preserves Python's resolution and its errors

#### Scenario: A group uses another receiver name
- **WHEN** a group method uses a receiver name other than `self`
- **THEN** Python binds its receiver and its dependencies resolve from its owning module
- **AND** a group function without a receiver is declared as `@staticmethod`
- **AND** a method can be called through its class with an explicit instance, including as a keyword argument
- **AND** bound methods and streams use their module's settings even when called from a fresh task context
- **AND** a static async generator resolves its dependencies

#### Scenario: An individual action method uses another receiver name
- **WHEN** an async method decorated with `@action` uses a receiver name other than `self`
- **THEN** Python binds the instance at runtime whether or not its class is an action group
- **AND** separately declared action fields and static methods remain unbound

#### Scenario: An async class method belongs to a module
- **WHEN** an interface declares a group with an async class method
- **THEN** Python binds the actual group class and dependencies use that group's module settings
- **AND** interface declarations are preserved in either decorator order

#### Scenario: A synchronous class method belongs to a module
- **WHEN** an interface declares a group with a synchronous class method
- **THEN** calling the method uses the group class and its module settings
- **AND** inspecting the bound method preserves each explicit interface declaration once

#### Scenario: A synchronous class method yields values
- **WHEN** a synchronous class method yields values
- **THEN** iteration uses the group class and module settings
- **AND** inspecting the bound method preserves each explicit interface declaration once

#### Scenario: An async class method yields values
- **WHEN** an async class method yields values
- **THEN** iteration uses the group class and module settings
- **AND** inspecting the bound method preserves each explicit interface declaration once
- **AND** an existing interface-declared generator retains its declaration

### Requirement: Ready adapters register declared capabilities automatically
Modular SHALL select the native actions exposed by the explicitly included modules. Boot SHALL pass only those bound actions and their declarations to interface adapters, without passing a host, facade, or settings. Each adapter SHALL register its matching declarations and use the shared action contract to read callable inputs, outputs, and descriptions. Users SHALL NOT need to write forwarding endpoints, tools, commands, forms, or event handlers for ordinary declared bindings.

#### Scenario: A REST adapter registers an included module
- **WHEN** REST includes catalog and Boot runs the configured adapter
- **THEN** catalog's public REST-declared actions are registered as endpoints invoking those native actions
- **AND** unrelated private actions and declarations for unselected interfaces are not published

#### Scenario: Test a REST application with the shared testing extra
- **WHEN** a project installs `fastsprout[rest,testing]`
- **THEN** its REST test client and required HTTP client are available without a separate testing-rest extra
- **AND** the app's lifespan surrounds the HTTP client, including when a test raises
- **AND** each request receives its own copy of the lifespan state

#### Scenario: Other interfaces reuse the same action contracts
- **WHEN** MCP, CLI, TUI, and events adapters include catalog and run alongside web
- **THEN** they register their declared tools, commands, basic input/result forms, and subscriptions from the same public actions
- **AND** no per-interface copies of the business implementation or duplicate input/output schemas are required

### Requirement: Adapter exposure can select capabilities
An adapter SHALL be able to expose a whole action group, a selected subset of its actions, or an individual use case. A capability SHALL support multiple interfaces. Pure public utilities SHALL remain ordinary local imports without mandatory remote execution wrappers.

#### Scenario: Web and MCP share selected capabilities
- **WHEN** a web application exposes a service subset and embeds an MCP interface for one of those capabilities
- **THEN** both interfaces can share the same active module runtime
- **AND** unrelated service methods and pure utilities are not automatically published

#### Scenario: A module is selected for only one adapter
- **WHEN** web includes catalog and orders while MCP includes catalog only
- **THEN** MCP does not register orders capabilities even when their actions have MCP declarations
- **AND** the presence of a declaration does not activate its interface or broaden another adapter's selection

### Requirement: Invocation enters the module boundary before dependency resolution
Public native action calls SHALL select their module's invocation scope before resolving dependencies. The boundary SHALL apply to group methods, aliases, and individual use cases, including previously saved callables.

#### Scenario: Saved service method uses its module configuration
- **WHEN** a service method is saved and later called while its module is active
- **THEN** its dependencies resolve from that module's selected configuration
- **AND** calling the same saved method after the module closes raises a FastSprout error before resolving new dependencies

#### Scenario: Group function follows its own module activation
- **WHEN** two active module instances expose the same action group class with a function that does not take `self`
- **THEN** each instance's function resolves dependencies from its own module settings
- **AND** a function saved from one instance raises a FastSprout error after that instance closes

#### Scenario: A facade saves a group function during construction
- **WHEN** the facade saves a group function before the group is bound to the module
- **THEN** calls through the saved function still use the owning module's settings, including calls from another module
- **AND** the saved function rejects calls after its module closes

#### Scenario: A saved group outlives its module
- **WHEN** a caller saves a public group and calls it after its module closes
- **THEN** the call raises a FastSprout error before resolving new dependencies
- **AND** restarting the module creates a new group while the saved group remains inactive

#### Scenario: An installed dependency is restarted with its consumer
- **WHEN** Boot restarts an installed consumer and its automatically discovered dependency
- **THEN** the new dependency uses the current module settings
- **AND** neither the old consumer action nor the old dependency group can be called within the new activation

#### Scenario: An action depends on another exposed group's async method
- **WHEN** a module action depends on an unbound async method of another group exposed once by that module
- **THEN** the dependency uses that exposed group and the module's settings
- **AND** an explicit provider remains authoritative
- **AND** multiple matching exposed groups without a provider produce a FastSprout error

#### Scenario: An action depends on another exposed group's synchronous method
- **WHEN** a module action depends on an unbound synchronous method of another group exposed once by that module
- **THEN** the dependency uses that exposed group and the module's settings
- **AND** explicit providers and ambiguous groups follow the same rules as async methods
- **AND** ordinary Python calls, inherited methods, and decorated functions retain their behavior

#### Scenario: An action depends on another group's synchronous yield resource
- **WHEN** a module action depends on an unbound synchronous generator method of another exposed group
- **THEN** it receives the resource from that group's instance with its module settings
- **AND** the resource closes after the action, including on failure
- **AND** explicit providers, ambiguity, and dependency caching retain their normal behavior

#### Scenario: An action depends on another group's async yield resource
- **WHEN** a module action depends on an unbound async generator method of another exposed group
- **THEN** it receives the resource from that group's instance with its module settings
- **AND** the resource closes after success, failure, or cancellation
- **AND** an unowned group can be constructed using asynchronous dependencies
- **AND** explicit providers, ambiguity, and dependency caching retain their normal behavior

#### Scenario: An action depends on an async method declared in its own group
- **WHEN** an action uses `Depends(method)` to refer to an async method or async generator defined earlier in the same class body
- **THEN** the dependency uses the current group instance, including outside a module
- **AND** different group instances keep their own identity and module settings
- **AND** generator dependencies close their resources after the action
- **AND** independently decorated methods work as dependencies
- **AND** using the original function independently preserves its dependency behavior

#### Scenario: A synchronous action depends on a method in its own group
- **WHEN** a synchronous action uses `Depends(method)` to refer to a method defined earlier in the same class body
- **THEN** the dependency uses the current group instance, including outside a module
- **AND** separate instances retain their own identity and module settings
- **AND** enclosing invocation arguments and dependency cache remain available
- **AND** yield resources and generator actions retain their normal lifetimes

#### Scenario: An explicit absent receiver is not replaced
- **WHEN** a synchronous method or generator is explicitly called with `None` as its receiver inside another group invocation
- **THEN** a local method dependency does not use the enclosing group's instance
- **AND** a standalone function still inherits the enclosing invocation context

#### Scenario: An action group has no weak-reference support
- **WHEN** a public action group uses ordinary slots without weak-reference support
- **THEN** it uses the owning module's settings without additional declarations
- **AND** the same ownership and closed-module rules apply

#### Scenario: An action group has a subclass hook
- **WHEN** an action group inherits a class that requires arguments in its subclass hook
- **THEN** decorating the group preserves the original class
- **AND** does not invoke that hook again

#### Scenario: An action group survives its finalizer
- **WHEN** a slotted group remains reachable after its own finalizer runs
- **THEN** it still belongs to its original module activation
- **AND** calling it after the activation closes raises a FastSprout error

#### Scenario: An individual action is exposed by two activations
- **WHEN** two active module instances expose the same native function action through their facades and have different settings
- **AND** a caller saves both facade actions and invokes them from the same context
- **THEN** each action uses the settings of its own activation
- **AND** closing one activation does not invalidate the other action
- **AND** this also works when the facade exposes the action through a read-only property

#### Scenario: An individual action is used as a dependency
- **WHEN** an action from a module facade is used as another action's dependency
- **THEN** its own dependencies resolve using the owning module's settings
- **AND** the owning module is checked before any of those dependencies are resolved

#### Scenario: An action dependency has arguments bound with partial
- **WHEN** a caller uses a saved action with arguments bound through `functools.partial` as a dependency
- **THEN** its bound arguments are preserved and its dependencies resolve with the original module's settings
- **AND** postponed annotations for unbound dependencies are resolved from the wrapped action
- **AND** a partial saved from a closed activation cannot resolve dependencies even after the module restarts

#### Scenario: A facade constructor depends on a saved action from another module
- **WHEN** a module's facade constructor uses a saved action from another active module as a dependency
- **THEN** the action's dependencies use the action owner's settings and provider overrides
- **AND** the constructor's other dependencies continue to use its own module's settings and provider overrides

#### Scenario: A consumer overrides the function behind a saved action
- **WHEN** a consumer registers a provider override for the underlying function of a saved facade action and passes the saved action to `Depends`
- **THEN** resolution invokes the saved action through its owner
- **AND** the action still raises a FastSprout error if that owner has closed

#### Scenario: A facade exposes a native class action
- **WHEN** a facade exposes an `Action` instance through an annotated field
- **THEN** the field preserves the action instance
- **AND** direct and dependency calls use its owning module's settings
- **AND** the instance rejects calls after its owning module closes
- **AND** activation rejects another module exposing the same instance as its own

#### Scenario: Constructor code saves an individual action also exposed by an alias
- **WHEN** a facade saves an individual action during construction and exposes the same declaration under another name
- **THEN** the saved action and public aliases refer to the same bound callable
- **AND** it uses the module's settings while active and rejects calls after shutdown

#### Scenario: Another module exposes a bound action
- **WHEN** a facade declares a public field containing an action already bound to another module
- **THEN** activation raises a FastSprout error naming the field
- **AND** that action remains callable through the owning module
- **AND** the boundary linter flags direct assignments from a typed dependency's statically identified native action, including decorated functions, methods, and class actions

#### Scenario: An alias binds arguments of another module's action
- **WHEN** a facade field or a public action-group member uses `functools.partial` to expose an action already owned by another module
- **THEN** activation rejects the alias and identifies the field or group member
- **AND** the boundary linter marks direct assignments to annotated facade fields when the standard partial and foreign action are identifiable from source
- **AND** calling the original action through its owner or using it locally as a dependency remains valid

#### Scenario: A service composes an unowned bound method
- **WHEN** a module's service assigns a bound method from a standalone action group to one of its public members
- **THEN** calling the alias runs the receiving service's dependency checks using its module settings
- **AND** the original group's method remains independently callable
- **AND** if the source is already owned by another module when the receiving module starts, activation rejects the alias

#### Scenario: An alias's source is activated after its receiving module
- **WHEN** another module takes ownership of the source of a live service alias
- **THEN** direct and injected calls through the saved alias raise a FastSprout error
- **AND** the original action and aliases between groups owned by the same module remain callable

#### Scenario: An annotated property returns a native action
- **WHEN** a facade property with a return annotation exposes a native class action
- **THEN** reading the property preserves the action instance and its module settings
- **AND** reading a property that returns an individual action already owned by another module raises a FastSprout error naming the property
- **AND** the owning module can still call the original action

#### Scenario: An action dependency returns to its consumer module
- **WHEN** an action in module B resolves an action from module A as a dependency
- **THEN** A's action uses A's settings
- **AND** B's remaining dependencies and action body use B's settings

#### Scenario: An installed quote module calls its pricing dependency
- **WHEN** an adapter selects the installed quote module and requests a quote
- **THEN** Boot activates the pricing module from the quote distribution's declared dependencies
- **AND** the quote action obtains the actual price through the pricing facade
- **AND** pricing and quote acceptance apply their own settings and share the invocation context
- **AND** both modules expose their business operation without a status action or status schema

#### Scenario: Modules reuse a dependency provider
- **WHEN** B calls an action in A and both modules configure the same provider function with different dependencies
- **THEN** each provider invocation resolves using its own module's configuration
- **AND** the shared function does not cause a false circular-dependency error

#### Scenario: An action uses an unhashable provider
- **WHEN** an action declares a callable provider whose class does not define a hash
- **THEN** the provider is resolved without requiring changes to its class
- **AND** the action receives its result
- **AND** repeated uses of one instance respect `use_cache`, while distinct instances remain independent even when equal

#### Scenario: An unhashable provider implements a configured contract
- **WHEN** independent module activations register an unhashable callable for a dependency contract
- **THEN** each callable resolves with its own module's settings, for both providers and overrides

#### Scenario: An action calls another module using unhashable providers
- **WHEN** an action in B calls an action in A and each action uses an unhashable provider
- **THEN** the providers use their respective modules' settings
- **AND** request resources close on completion, failure, and cancellation

#### Scenario: An injected action's resource is closed
- **WHEN** an action used as a dependency acquires a yielding resource
- **THEN** resource cleanup uses the action's owning module settings
- **AND** failure or cancellation reaches the resource and the caller

#### Scenario: Concurrent actions request an uncached resource
- **WHEN** concurrent calls in the same invocation resolve the same async provider with `use_cache=False`
- **THEN** each call can enter the provider without waiting for another call to finish acquiring its resource
- **AND** each resource uses the owning module's settings and is released once when the invocation closes

#### Scenario: An action group reads a synchronous resource field
- **WHEN** a module action reads a group field backed by a synchronous yield dependency within an invocation
- **THEN** it receives the yielded value under the group's owning module settings
- **AND** the invocation closes the resource with those settings and forwards any failure
- **AND** reading the field without an invocation raises a FastSprout error before entering the resource

#### Scenario: A data service produces a lazy result
- **WHEN** a module exposes a data service and its stream or bulk operation is consumed
- **THEN** its dependencies use the module's settings without changing the consumer's settings
- **AND** consumption started after the module closes raises a FastSprout error

#### Scenario: An awaited child calls a data service
- **WHEN** a child task calls a module's data service and returns before its parent invocation closes
- **THEN** the service's yielding dependencies close in their acquisition context with the owning module's settings
- **AND** a parent failure reaches those dependencies and the caller

#### Scenario: An installed module calls a data service in its dependency
- **WHEN** a module calls its installed dependency, which consumes a data-service stream
- **THEN** each module and the stream's resources use their own module settings
- **AND** concurrent hosts keep their settings and resources separate

#### Scenario: Optional lint diagnostics
- **WHEN** a linter reports a statically identifiable call after module shutdown
- **THEN** it identifies the invalid call's source location
- **AND** runtime checks remain authoritative without the linter

### Requirement: Nested calls preserve context without sharing independent requests
Nested local calls SHALL retain the appropriate typed invocation context. Independent concurrent requests and hosts SHALL isolate context values and provider caches, with cleanup after success, failure, and cancellation.

#### Scenario: Concurrent requests call nested modules
- **WHEN** two requests carrying different context values concurrently execute B -> A
- **THEN** each nested call sees its own request's context
- **AND** neither request's cached values or context leak into the other or a later request

#### Scenario: An interrupted request is followed by another request
- **WHEN** a nested local invocation raises an error or is cancelled
- **THEN** its context provider closes once and receives the original interruption
- **AND** a later request on the same host creates a new context shared by its own nested calls

#### Scenario: An installed consumer request is cancelled after calling its provider
- **WHEN** a request on a host calls from the installed consumer into its installed provider and is cancelled before returning
- **THEN** both modules see the same request context and its provider closes once with the cancellation
- **AND** a later request on the same host completes with a fresh context

### Requirement: Middleware has a defined invocation boundary
Module middleware SHALL run in a deterministic order around invocation results, errors, and cancellation, and SHALL always clean up entered resources. Adapter integration SHALL neither bypass nor duplicate the same middleware boundary.

#### Scenario: A nested invocation fails
- **WHEN** B calls A and A raises a public error or the request is cancelled
- **THEN** entered middleware unwinds in the defined order for both module boundaries
- **AND** each boundary runs its cleanup exactly once

### Requirement: Lazy consumption owns its required resources
Streams and lazy results SHALL remain lazy and retain required invocation resources until consumption completes, fails, or is closed early. The boundary SHALL preserve supported iterable forms and SHALL NOT make transaction boundaries depend on chunk boundaries.

#### Scenario: An unread router query outlives its context
- **WHEN** a caller prepares a lazy query but does not consume it before leaving its DataR context
- **THEN** normal exit and rollback do not open a connection merely to finalize that unread query

#### Scenario: An invalid chunk size cannot start a bulk operation
- **WHEN** a caller constructs a DataS bulk operation with a nonpositive chunk size
- **THEN** construction raises a `FastSproutError` compatible with `ValueError` before consuming input
- **AND** iterating a directly chunked stream with the same invalid size raises the same framework error

#### Scenario: Consumer closes a data stream early
- **WHEN** a consumer reads part of a public data-service stream and closes its iterator
- **THEN** only the requested portion is processed and the stream's invocation resources are released
- **AND** no remaining input is materialized solely for cleanup
- **AND** a synchronous or asynchronous generator supplying a bulk stream closes with the stream

#### Scenario: Consumer closes a concatenated stream early
- **WHEN** a caller closes a concatenated stream while consuming a data-service source
- **THEN** the active source closes immediately while its owning module is still active
- **AND** subsequent sources remain unconsumed
- **AND** an exception or cancellation thrown into the concatenation reaches the active source before it closes

#### Scenario: An entity or value stream transformation stops early
- **WHEN** a caller closes a transformed data-service stream or a transformation stops after reaching its limit
- **THEN** each active transformation closes its input before returning
- **AND** the original source releases its resources in its owning module's context

#### Scenario: An interrupted transformation forwards the original error
- **WHEN** a consumer throws an exception, cancellation, or an exception group containing cancellation into an active chain of lazy entity or value transformations
- **THEN** the underlying data-service source receives that same error before cleanup
- **AND** the error reaches the caller

#### Scenario: An adapter stops consuming joined data-service streams
- **WHEN** an adapter joins two module-owned streams in one DataR context and stops after a result
- **THEN** the buffered source and the active source each release resources with their owning module's settings
- **AND** an error thrown into the join reaches the active source before it closes

#### Scenario: An async generator recovers from a consumer error
- **WHEN** the consumer throws an error into a dependency-managed async generator
- **THEN** the generator receives the error and may yield another value
- **AND** invocation resources remain active until the generator completes or closes
- **AND** this also applies when an async iterable supplies the generator through its iterator protocol

#### Scenario: A consumer aborts a partially read data-service batch
- **WHEN** a consumer throws an exception or cancellation into an active bulk stream
- **THEN** its invocation resources see the original exception in the owning module's context and close once
- **AND** a suspended synchronous or asynchronous generator input receives that same exception
- **AND** the error reaches the caller without advancing another batch

#### Scenario: A stream uses a task-bound resource
- **WHEN** a data-service stream acquires a resource that must close in its acquiring task
- **THEN** normal completion and early closure release it in that same task
- **AND** the consumer's module context remains unchanged

#### Scenario: A stream is prepared before its group is bound
- **WHEN** a stream is prepared before its action group is bound to an active module
- **AND** the stream is consumed after the group is bound
- **THEN** its task-bound resources still close in the task that acquired them

#### Scenario: Sequential tasks consume one stream
- **WHEN** separate tasks sequentially read and close the same stream
- **THEN** each task-bound resource still closes in the task that acquired it

#### Scenario: An abandoned stream is finalized
- **WHEN** a partially consumed stream is garbage-collected while its module is active
- **THEN** its task-bound resources close in the task that acquired them
- **AND** any internal execution task terminates

#### Scenario: A suspended stream resource reaches its deadline
- **WHEN** a task-bound resource reaches its deadline between stream items
- **THEN** the resource's timeout or cancellation behavior reaches the consumer without hanging
- **AND** the resource is released in its acquiring task

#### Scenario: A stream continues after cancellation
- **WHEN** stream code catches cancellation and yields further values
- **THEN** the consumer receives values without eagerly exhausting the remaining stream

#### Scenario: A consumer reports an error after a timeout
- **WHEN** a consumer throws an error into a suspended stream after its resource deadline
- **THEN** the error reaches the stream rather than being replaced by a value produced during timeout handling

#### Scenario: A data-service mapper accesses module settings
- **WHEN** a caller consumes a public data-service map stream
- **THEN** its mapper and dependencies use the owning module's settings
- **AND** those settings do not leak into the consumer's context

#### Scenario: An adapter aborts a projected DataS query
- **WHEN** a caller throws an error or cancellation into an active DataS query, map, or join stream
- **THEN** the underlying router sources that are still open receive the same exception before closing
- **AND** cleanup runs once with the owning module's settings

#### Scenario: An error exits a shared DataR context
- **WHEN** a caller exits a DataR context with an error or cancellation after opening multiple connection managers
- **THEN** each manager receives the original exception when released
- **AND** suppression by one manager does not hide the exception from the others or from the caller

#### Scenario: A pending lazy result outlives its module
- **WHEN** consumption is first attempted after the owning module has closed
- **THEN** consumption fails without reviving that activation

#### Scenario: Concurrent callers await one lazy data-service result
- **WHEN** another caller awaits the same lazy result while its bulk operation is running
- **THEN** both callers receive the completed result without consuming the stream twice
- **AND** the operation uses the owning module's settings and releases its resources once

#### Scenario: A suspended stream outlives its module
- **WHEN** a module closes while a partially consumed, suspended stream owns resources
- **THEN** those resources close with the module's settings before shutdown finishes
- **AND** subsequent consumption cannot use the closed activation

#### Scenario: An adapter interrupts a data-service stream
- **WHEN** an adapter fails or is cancelled with a partially consumed DataS query
- **THEN** its database session closes before Boot returns the interruption
- **AND** subsequent consumption cannot use the closed activation

#### Scenario: An adapter fails with streams open
- **WHEN** an adapter fails or Boot is cancelled while suspended streams own resources
- **THEN** each resource receives the failure or cancellation during cleanup
- **AND** one resource suppressing it does not prevent other resources or the Boot caller from receiving it
- **AND** a nested suspended stream closes before its caller finishes cleanup

#### Scenario: A module finalizer starts a stream
- **WHEN** a module resource finalizer starts a stream and leaves it suspended
- **THEN** the stream closes in the owning module's context before earlier resources close
- **AND** the stream receives the failure active on the module's cleanup stack, including a failure raised by the finalizer itself

### Requirement: Only declared context data crosses process boundaries
Remote invocation SHALL transfer only explicitly supported context data and reconstruct the consumer-visible context at the destination. Injectors, caches, live connections, and other runtime resources SHALL remain local.

#### Scenario: Context follows an actual remote request
- **WHEN** a configured adapter carries a request or event between two real processes
- **THEN** the declared context values are available in the receiving module and its middleware
- **AND** no runtime resources or provider caches are serialized

### Requirement: Process separation preserves public failures and cleanup
The real two-process acceptance flow SHALL preserve public results, domain errors, cancellation behavior, and contract compatibility. A mocked or locally substituted provider SHALL NOT count as evidence of remote execution.

#### Scenario: Remote business validation fails
- **WHEN** the installed provider process rejects a real request using a public domain error
- **THEN** the consumer observes the specified public failure and both sides release their owned invocation resources
- **AND** the test records an actual process boundary with unchanged module business code

### Requirement: Dependency injection respects explicit callable signatures
Dependency resolution SHALL use the annotations of an explicitly supplied callable signature, including for partial functions and callable instances.

#### Scenario: An explicit signature declares a dependency
- **WHEN** a callable exposes an explicit signature whose parameter is annotated with a FastSprout dependency
- **THEN** injection resolves that dependency from the effective signature even when the underlying callable has a different annotation

### Requirement: Dependencies in type aliases
Dependency injection SHALL resolve dependency markers and their concrete types through Python type aliases, including generic aliases. An alias unavailable at runtime SHALL preserve an ordinary parameter default.

#### Scenario: An alias declares a generic dependency
- **WHEN** a generic type alias wraps a dependency marker and is specialized with a concrete type
- **THEN** injection resolves the dependency using that concrete type

#### Scenario: A runtime-unavailable alias has a default
- **WHEN** an ordinary parameter uses an unavailable type alias and supplies a default
- **THEN** injection preserves that default

### Requirement: Dependency marker precedence
Dependency resolution SHALL follow the last applicable Annotated marker, including FastAPI request fields when FastAPI is installed.

#### Scenario: Annotations contain multiple dependency markers
- **WHEN** an annotated parameter declares multiple dependency markers
- **THEN** injection resolves the last dependency marker

#### Scenario: A request field follows a dependency marker
- **WHEN** an annotated parameter has a FastAPI request field after a dependency marker
- **THEN** injection does not resolve the earlier dependency marker

### Requirement: Independent dependency caches with shared resources
An invocation SHALL be able to isolate dependency caching while retaining its active resource scope. Exiting that isolation SHALL restore the previous cache, including on failure.

#### Scenario: An isolated call fails inside an active resource scope
- **WHEN** a call isolates its cache while resources are active and then fails
- **THEN** the resources remain in their original scope
- **AND** the previous dependency cache is restored

### Requirement: Distinguishable FastSprout dependency markers
FastSprout dependency markers SHALL remain distinguishable from native FastAPI dependency markers while remaining compatible with FastAPI. The marker SHALL also work without FastAPI installed.

#### Scenario: An interface receives both kinds of dependencies
- **WHEN** an interface examines a FastSprout dependency and a native FastAPI dependency
- **THEN** it can identify which marker belongs to FastSprout

#### Scenario: FastAPI is not installed
- **WHEN** FastSprout constructs a dependency marker without FastAPI installed
- **THEN** the marker remains identifiable and dependency injection works

### Requirement: Registering streams during module cleanup
Module cleanup SHALL safely handle streams registered concurrently while suspended streams are being scheduled for cleanup.

#### Scenario: A worker registers a suspended stream during cleanup
- **WHEN** a worker registers a suspended stream while module cleanup schedules previously registered streams
- **THEN** cleanup closes both streams without failing due to the concurrent registration
