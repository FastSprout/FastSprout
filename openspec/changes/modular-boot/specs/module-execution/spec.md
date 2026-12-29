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
- **THEN** the method retains unrelated group configuration, while its explicit route replaces the generated REST route
- **AND** native action wrapping and method binding preserve those declarations and the method's types

#### Scenario: An existing action is assigned to a group or facade
- **WHEN** a separately declared action is exposed as a group or facade field
- **THEN** its interface declarations remain attached to the bound action
- **AND** the interface can expose the assigned action without redeclaring it

#### Scenario: An action is bound before another interface declaration is added
- **WHEN** an interface reads both the source action and an earlier bound callable
- **THEN** each explicit declaration is reported once, including a declaration added after binding
- **AND** two explicit uses of the same binding object are still reported separately

#### Scenario: Boot supplies native actions to an interface
- **WHEN** an interface includes a module and Boot starts it
- **THEN** the interface receives the module's bound actions that declare that interface
- **AND** calling those actions uses the module's settings
- **AND** those actions do not need to be exposed through a facade

#### Scenario: A group annotation uses Python class scope
- **WHEN** a deferred method annotation resolves a name in its class
- **THEN** interface declaration preserves Python's resolution and its errors
- **AND** an async method assigned from another class keeps its original class scope
- **AND** annotation metadata is not evaluated again when the action is invoked or exposed through REST

#### Scenario: A group uses another receiver name
- **WHEN** a group method uses a receiver name other than `self`
- **THEN** Python binds its receiver and its dependencies resolve from its owning module
- **AND** a group function without a receiver is declared as `@staticmethod`
- **AND** a method can be called through its class with an explicit instance, including as a keyword argument
- **AND** bound methods and streams use their module's settings even when called from a fresh task context
- **AND** a static async generator resolves its dependencies

#### Scenario: A local group quotes its receiver type
- **WHEN** a bound group method annotates its receiver with its locally defined class name
- **THEN** native and REST invocation resolve that type from the receiver and use the module's settings
- **AND** other resolvable annotations are retained without evaluating their metadata twice

#### Scenario: An already supplied argument has an unavailable type name
- **WHEN** a function argument's string annotation contains an unavailable simple type name and the caller supplies its value
- **THEN** dependency injection keeps the argument and resolves the remaining annotations once
- **AND** an unavailable unsupplied type or an error in annotation metadata still raises
- **AND** an explicitly supplied signature controls which annotations are resolved
- **AND** annotations are resolved in declaration order, so an earlier annotation can make a later type available without repeated metadata evaluation
- **AND** a module-less `ForwardRef` to a simple type name follows the same rules
- **AND** an explicitly module-owned `ForwardRef` resolves in its specified module

#### Scenario: An action group refers to a type declared later
- **WHEN** a group method has string annotations and a later simple type name is unavailable at declaration
- **THEN** earlier annotations are resolved in order without repeating their metadata
- **AND** other unavailable nested type names remain declarable
- **AND** a type introduced by earlier metadata is validated and metadata errors remain visible
- **AND** the same ordering applies when the only unavailable type is inside a generic or union, while `no_type_check` still avoids annotation evaluation
- **AND** an error raised by a generic type's own code is not treated as an unresolved type
- **AND** an explicitly supplied method signature follows the same ordering and controls which annotations are resolved
- **AND** conditional type expressions follow the same ordering, preserving errors from condition names distinct from unavailable type names

#### Scenario: An individual action method uses another receiver name
- **WHEN** an async method decorated with `@action` uses a receiver name other than `self`
- **THEN** Python binds the instance at runtime whether or not its class is an action group
- **AND** separately declared action fields and static methods remain unbound
- **AND** mypy and Pyright accept a bound method with a schema input and reject an incompatible input, including when REST declares it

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
Modular SHALL discover interface-declared native actions in included modules independently of their facades. Boot SHALL pass bound actions and their declarations to interface adapters. Adapters SHALL register matching declarations using the shared action contract, without requiring forwarding implementations or facade registrations. The linter SHALL diagnose statically identifiable ambiguous action ownership before startup.

#### Scenario: A REST adapter registers an included module
- **WHEN** REST includes catalog and Boot activates the configured adapter's modules
- **THEN** catalog's REST-declared actions are registered as endpoints invoking those native actions, whether or not they appear in its facade
- **AND** interface exposure alone does not make an action available to other modules
- **AND** declarations for unselected interfaces are not published

#### Scenario: A client discovers MCP tools
- **WHEN** a client initializes a Streamable HTTP session on a Network mount or a stdio session through Console
- **THEN** the SDK SHALL expose selected `@mcp` actions and services with module-qualified names, public inputs and descriptions
- **AND** Boot SHALL supply dependencies from the active module and keep them out of the tool schema
- **AND** the client SHALL receive structured results or tool errors
- **AND** duplicate names and streaming results SHALL fail registration

#### Scenario: Messaging delivers an event to a schema action
- **WHEN** a selected action declares `@event(OrderEvent)` and the broker delivers a matching event
- **THEN** Messaging SHALL preserve an accepted event instance or validate the payload against the action request schema
- **AND** a trigger without a request SHALL receive no positional payload
- **AND** the bound action SHALL run with its module dependencies and report results and errors through the existing event state
- **AND** importing a passive declaration SHALL NOT subscribe it to a process-wide bus

#### Scenario: An included module depends on another module
- **WHEN** an included module's REST action uses an installed dependency's facade
- **THEN** Boot activates the dependency and the action uses it
- **AND** the dependency's routes are not published unless it is included
- **AND** the action does not need to be exported from the included module's facade

#### Scenario: An action has no unambiguous module owner
- **WHEN** more than one module is declared in the same Python module
- **AND** an interface-declared action is not owned by any of their facades
- **THEN** the linter reports the ambiguous action
- **AND** startup does not raise an ownership error
- **AND** the action is not registered for an arbitrary module

#### Scenario: An installed module's action is defined in another file
- **WHEN** an interface-declared action is already loaded from a Python file owned by the module's installed distribution
- **THEN** the adapter registers it with the module's settings, independently of its public facade
- **AND** discovery does not import unrelated files from the distribution
- **AND** actions without a unique owner are not registered for an arbitrary module
- **AND** statically identifiable ownership conflicts are reported by the linter
- **AND** editable installations use their local project metadata when source files are absent from the distribution record

#### Scenario: An installed module has no facade
- **WHEN** REST starts a namespace selected without a facade
- **THEN** the route prefix uses the version of the distribution owning its source, including editable installations
- **AND** unrelated distributions do not determine the version
- **AND** multiple distributions owning the same source produce a FastSprout error
- **AND** a Python namespace package without `__init__.py` uses its project or distribution version
- **AND** multiple project or distribution owners of that namespace produce a FastSprout error

#### Scenario: A facade-free package has loaded action files
- **WHEN** a selected package has interface actions in already loaded submodules within its package directories
- **THEN** those actions use the selected module's settings, name and version
- **AND** discovery does not import unreferenced files or include files outside the package directories
- **AND** actions with competing module declarations are not assigned an arbitrary owner
- **AND** overlapping selected namespaces raise a FastSprout error instead of exposing an action twice
- **AND** an imported module object retained by its external facade's namespace or an external parent package does not create an ambiguity
- **AND** a shared parent package re-exporting a locally declared module does not hide the ambiguity

#### Scenario: Facades and actions are declared in separate files
- **WHEN** installed package files each declare a module facade and its own interface actions
- **THEN** each action belongs to the facade declared in its file
- **AND** including one module does not publish the other module's actions

#### Scenario: An existing action opts into REST
- **WHEN** a public facade field holds a callable implementing a Core action contract with an explicit REST declaration
- **THEN** REST registers the original action and preserves its signature and return type, including async iterators
- **AND** a callable class can declare the binding on `__call__`, including when its instances use `__slots__`
- **AND** assigning a REST-decorated standalone function to a `Facade` field preserves its inferred Python signature, including keyword arguments

#### Scenario: Test a REST application with the shared testing extra
- **WHEN** a project installs `fastsprout[rest,testing]`
- **THEN** its REST test client and required HTTP client are available without a separate testing-rest extra
- **AND** the app's lifespan surrounds the HTTP client, including when a test raises
- **AND** each request receives its own copy of the lifespan state

#### Scenario: REST derives a route from a public action hierarchy
- **WHEN** a selected public service opts into REST
- **THEN** service class names end in `Service` and Common omits that suffix from each generated segment, so `ItemsService` contributes `/items`
- **AND** the `service-class-name` linter reports service declarations that omit the suffix
- **AND** generated segments use kebab-case, so `ItemModelService` contributes `item-model` and `lookup_item` contributes `lookup-item`
- **AND** multiple direct actions append their names
- **AND** a flat action's first required scalar input becomes the path key with its declared name, and its other scalar inputs remain in the query
- **AND** action query names use kebab-case by default, with explicit FastAPI `Query` aliases taking precedence
- **AND** fields of a schema passed through `Query()` use kebab-case by default without requiring explicit field aliases, while explicitly configured aliases remain valid
- **AND** the schema's existing input aliases also remain accepted, OpenAPI shows the kebab-case names, and before validators receive the schema's existing input names
- **AND** these names and validation errors remain consistent when FastAPI rebuilds overridden dependencies
- **AND** an explicit route template keeps its declared spelling
- **AND** generic aliases of models and collections use the request body, including nullable aliases, while scalar aliases follow scalar routing
- **AND** nested services add name segments without inserting path keys
- **AND** REST maps the common operation semantics to HTTP methods without inferring safe reads from arbitrary action names

#### Scenario: An action receives native HTTP headers
- **WHEN** a REST action declares FastAPI headers with default conversion, disabled underscore conversion, or explicit aliases
- **THEN** requests, validation errors, and OpenAPI use the same header names as native FastAPI

#### Scenario: REST generates routes for a DataS service
- **WHEN** a selected `DataS[BookEntity]` service declares `@rest`
- **THEN** REST exposes its enabled list, create, get, update, and delete operations under the service path
- **AND** REST uses the entity's identifier type and the service's configured read and write schemas
- **AND** default request and response schemas filter fields according to entity visibility
- **AND** the service declares DataS settings through `config = DataS.options(...)`, independently of its interfaces
- **AND** a configured patch schema exposes a PATCH route calling the enabled DataS patch operation
- **AND** the declaration accepts read, create, update and patch schemas, pagination, dependencies, operations, chunk size and joins
- **AND** existing `DataSable` type annotations remain compatible
- **AND** configuring or constructing a DataS service rejects a chunk size that is not a positive integer
- **AND** configuring or constructing a DataS service rejects unknown operation names
- **AND** configuring or constructing a DataS service rejects invalid dependency markers
- **AND** configuring or constructing a DataS service rejects joins missing Joinable members while accepting structural implementations
- **AND** configuring or constructing a DataS service rejects pagination models that are not Page subclasses
- **AND** a REST binding on an overridden operation replaces its generated route
- **AND** explicit actions can coexist with the generated routes
- **AND** custom service routes use `@rest` decorators, and Pylint rejects native `APIRouter` declarations and route registration in services while allowing a custom router at the application level
- **AND** `joins = (Join(BookEntity.author_id, AuthorEntity, name="author"),)` adds a nested author to generated GET, POST, PUT, and configured PATCH responses and replaces `author_id` with `author.id` in those responses
- **AND** invalid join names, source fields, and target models raise a FastSprout error while REST prepares the routes
- **AND** generated write requests use the configured DataS write schemas, and DELETE returns no content
- **AND** REST loads the target's readable fields with one batched lookup per join declaration and returns null for missing related rows

#### Scenario: A DataS service configures a read DTO
- **WHEN** a service declares `DataS[BookEntity, BookRead]` and `DataS.options(read_schema=BookRead)`
- **THEN** direct operations returning records use `BookRead` and REST uses its readable fields
- **AND** a constructor override is accepted when its type matches the explicitly declared read type
- **AND** a service that allows multiple read types declares a result type covering each of them

#### Scenario: PUT replaces only supplied fields
- **WHEN** a client sends one or more writable fields to the generated item PUT route
- **THEN** CRUD replaces those fields and preserves omitted fields without requiring a separate update schema
- **AND** request validation and OpenAPI preserve each field's type, constraints, aliases and nullability

#### Scenario: REST publishes bulk CRUD operations
- **WHEN** a selected DataS service enables bulk operations
- **THEN** REST exposes bulk create, update, patch, and delete on its `/bulk` path using the corresponding HTTP methods
- **AND** `POST /bulk/upsert` creates or updates records, while `PUT /bulk` updates existing records
- **AND** route validation reports conflicts with the reserved bulk path
- **AND** Pylint reports statically identifiable conflicts before execution and respects disabled operations and explicit overrides
- **AND** generated routes retain the service's validation, dependencies, and configured schemas

#### Scenario: An interface exposes a DataS service
- **WHEN** FastSprout provides an interface for exposing a DataS service, including REST, Web, CLI, TUI, Events, MCP, and gRPC
- **THEN** its usual interface declaration SHALL expose the service's existing actions
- **AND** a service exposed through multiple interfaces SHALL declare its entity and DataS settings once
- **AND** each interface SHALL support selecting which enabled DataS operations it exposes
- **AND** an Events declaration SHALL explicitly bind the event and its payload to a DataS operation

#### Scenario: Only DataS subclasses support operation selection
- **WHEN** a service uses `@rest.datas(operations=...)`, `@web.datas(...)`, `@grpc.datas(...)`, `@cli.datas(...)`, `@mcp.datas(...)` or `@tui.datas(...)`
- **THEN** the decorator SHALL preserve the concrete DataS subclass and narrow its enabled operations only on that interface
- **AND** ordinary interface decorators SHALL reject `operations`
- **AND** Pyright, mypy, Pylint and runtime validation SHALL reject selections on ordinary services
- **AND** the service SHALL specify the entity via DataS inheritance and shared settings via DataS.options, without a positional entity on the decorator

#### Scenario: Select DataS operations by interface group
- **WHEN** a DataS service declares `@all_in.datas("network", operations={"list"}, exclude={"mcp"})` and `@all_in.datas("console", operations={"create"})`
- **THEN** REST, Web and gRPC expose list, CLI and TUI expose create, and MCP receives no operations from these declarations
- **AND** an explicit interface selection overrides the group for that interface within the enabled service operations
- **AND** omitting group names selects both network and console without creating event subscriptions
- **AND** Pylint SHALL reject statically known overlapping group selections and runtime SHALL reject overlaps before registration

#### Scenario: REST selects DataS operations independently
- **WHEN** a DataS service declares `@rest.datas(operations={"get", "list"})`
- **THEN** REST exposes only those enabled DataS operations, including overrides
- **AND** other custom actions remain available through their REST declarations
- **AND** the service's native operations and settings remain unchanged
- **AND** invalid operation names or collections are reported by type checking, Pylint, and runtime validation
- **AND** Pylint reports a statically identifiable function or non-DataS class used as the selection target

#### Scenario: Static checks validate a DataS declaration
- **WHEN** a project checks a DataS service and its options
- **THEN** Pyright and mypy SHALL accept valid declarations and report invalid entity types, schema types, operation names, and option arguments using the public type signatures
- **AND** these type checks SHALL work without custom type-checker plugins or forks
- **AND** Pylint SHALL report misspelled option arguments and conflicting service settings

#### Scenario: REST publishes routes and OpenAPI by module and major
- **WHEN** Boot includes REST actions from modules with package versions `1.7.3` and `2.0.0rc1`
- **THEN** REST mounts their routes under `/api/{module}/v1` and `/api/{module}/v2` respectively
- **AND** REST uses the installed distribution name, namespace basename, or inline facade name without its `Facade` suffix, normalized to kebab-case
- **AND** an explicit REST prefix replaces `/api` for routes and docs without changing the module and version segments
- **AND** each module and major serves its own Swagger UI, ReDoc, and OpenAPI document
- **AND** modules of the same major can expose the same method and path under their own mounts
- **AND** two documented routes in the same module and major cannot share an HTTP method and OpenAPI path template, even if parameters have different names or converters
- **AND** a generated `:path` catch-all is registered after ordinary routes
- **AND** an integer converter is registered before an overlapping float converter on an otherwise matching path
- **AND** Modular uses installed distribution metadata or the nearest source project's static version for inline modules
- **AND** Boot does not start REST for an exposed action without a valid module version

#### Scenario: REST decorator combinations have one meaning
- **WHEN** more than one REST method decorator appears on an action
- **THEN** lint and route registration SHALL reject the combination except for GET with Query
- **AND** GET with Query SHALL register only the explicitly selected GET binding
- **AND** two explicit uses of the same REST binding are rejected, while metadata copied to a bound callable is counted once

#### Scenario: An action declares its HTTP response status by name
- **WHEN** a REST binding declares `status_code="HTTP_201_CREATED"`
- **THEN** REST uses the FastAPI status name for the response and OpenAPI
- **AND** supported deprecated FastAPI status aliases remain usable
- **AND** FastAPI derives the response schema from the action's return annotation
- **AND** typed status names include the HTTP status constants provided by supported FastAPI versions

#### Scenario: An action uses native HTTP dependencies
- **WHEN** a REST action declares FastAPI `Depends` or `Security`
- **THEN** FastAPI resolves it from the request and applies native dependency overrides
- **AND** when `Annotated` combines FastSprout and FastAPI markers, the last applicable marker determines the input as in FastAPI
- **AND** a dependency or field default combined with an incompatible `Annotated` FastAPI marker fails with a FastSprout error before serving
- **AND** OpenAPI includes any declared security scheme
- **AND** OAuth2 scopes reach `SecurityScopes` and appear in the operation's OpenAPI security requirements
- **AND** API keys in headers, cookies, or query parameters retain FastAPI's missing-key behavior, optional authentication, and OpenAPI security schemes
- **AND** HTTP Basic credentials retain FastAPI's validation, optional authentication, authentication challenge, and OpenAPI security scheme
- **AND** a FastSprout dependency containing native security receives its request-scoped values without losing module-owned dependencies or security documentation
- **AND** Core dependencies nested inside a native security provider use the active module's settings and dependency providers
- **AND** a Core provider accepting `Request` retains its module-owned dependencies
- **AND** FastSprout dependencies remain resolved by the action runtime
- **AND** `use_cache=False` invokes the dependency again while cached values remain isolated per request
- **AND** replacing the application's dependency override mapping affects subsequent HTTP and WebSocket requests
- **AND** changes made through `request.app` or `websocket.app` update the same application override mapping
- **AND** an explicitly configured router dependency override provider, including `None`, is respected as in FastAPI
- **AND** an explicit callable `__signature__` controls request and dependency annotations, even when a wrapped function has different annotations
- **AND** forward references and type parameters in that signature remain resolvable without evaluating replaced annotations

#### Scenario: A synchronous action is exposed over REST
- **WHEN** a public synchronous function or service method declares a REST binding
- **THEN** FastAPI runs it without blocking the event loop and resolves its native request dependencies
- **AND** FastSprout dependencies and the action's ordinary synchronous direct-call behavior remain available
- **AND** a direct synchronous call requiring an asynchronous dependency raises a FastSprout error

#### Scenario: A REST service inherits public actions
- **WHEN** a REST service inherits public synchronous, asynchronous, or async-generator methods
- **THEN** REST exposes those methods using the same conventions as methods declared on the service
- **AND** preparation of the service does not modify the parent class
- **AND** inspection of an inherited action still reaches the original parent method
- **AND** Python resolves deferred annotations in their original class scope without FastSprout replacing shadowed names
- **AND** a real error raised while evaluating an annotation is propagated without re-evaluating that annotation
- **AND** static synchronous and asynchronous methods on services and facades are exposed and retain their ordinary direct-call behavior
- **AND** asynchronous class methods retain their owning class, module settings, and action dependencies in either REST decorator order
- **AND** synchronous class methods retain their owning class, module settings, and lifecycle in either REST decorator order
- **AND** asynchronous generator class methods retain their owning class and module settings and close dependencies when the module stops
- **AND** synchronous generator class methods retain their owning class and module settings and preserve direct `send` and shutdown cleanup
- **AND** class streams retain FastAPI request validation and dependencies, document their parameters, and close their resources on disconnect

#### Scenario: An action uses native FastAPI request features
- **WHEN** an action uses native request and response types, validation, forms, file uploads, security, or background tasks
- **THEN** FastAPI handles these declarations with their normal semantics and documents them in OpenAPI where applicable
- **AND** the same action remains callable without a transport-specific copy
- **AND** a FastAPI `Path` alias is used in generated routes and accepted in explicit routes
- **AND** generic sequence aliases in explicit `Query` declarations accept repeated query values, including nullable aliases
- **AND** generic aliases of uploaded files retain implicit and explicit multipart handling, including optional files and aliases nested in repeated files
- **AND** an unmarked `BaseSchema` request with top-level `Path` or `list[Path]` fields is decoded and documented as multipart
- **AND** an unmarked upload schema with a default of `None` accepts its multipart fields, returns `None` when the body is absent, and documents the optional multipart body
- **AND** inferred multipart schemas retain `Annotated` field metadata and validators for required and optional uploads
- **AND** an action uses `fastsprout.core.Path` (the standard `pathlib.Path`) for a file and keeps its signature when called directly
- **AND** REST accepts file parts, rejects client-supplied server paths, and keeps `UploadFile` internal
- **AND** each file has an isolated temporary directory and remains available through the response and background tasks, including cleanup on failure or disconnect
- **AND** a `Path` return type produces a binary attachment with the basename and OpenAPI describes the file response
- **AND** explicit HTTP and WebSocket path parameters may be declared by FastAPI dependencies, including nested and route-level dependencies
- **AND** when `Annotated` contains multiple FastAPI parameter markers, generated paths and aliases follow the last applicable marker
- **AND** discriminated request unions and union response types retain their validation and OpenAPI schemas
- **AND** action dependencies remain available until FastAPI finishes the response and its background tasks
- **AND** a service's yielding field remains available through `self` during a streamed response or background task, closes once after the response, and receives failures
- **AND** background tasks scheduled by a streaming action can read its service fields, with separate values for concurrent requests
- **AND** service field access through `self` does not return values from a closed resource scope, while tasks using an active response or nested stream can still read them
- **AND** concurrent requests keep their own field values, and eager nested actions still close their own dependencies before returning
- **AND** independent action calls within the request retain separate dependency caches
- **AND** concurrently processed requests retain separate FastAPI dependency caches
- **AND** a returned file response supports native byte ranges and keeps action dependencies open until the file is sent
- **AND** an incompatible response type and no-body status fail at startup with a FastSprout error identifying the route and status
- **AND** a response annotation that FastAPI cannot use fails at startup with a FastSprout error identifying the route and preserving the original cause
- **AND** multipart requests support multiple files and form values, and uploaded files close after the response
- **AND** OAuth2 form providers nested in Core dependencies receive validated request fields while module settings remain available
- **AND** configured application and router body limits and multipart form limits apply to versioned routes when supported by FastAPI

#### Scenario: An HTTP action fails
- **WHEN** an action raises FastAPI's `HTTPException`
- **THEN** FastAPI returns its declared status and detail
- **AND** an unhandled server error returns 500 without its internal message when FastAPI debug mode is disabled
- **AND** OpenAPI lists an internal server error response for each HTTP action

#### Scenario: An application enables FastAPI debug mode
- **WHEN** a versioned action raises an unhandled error while FastAPI debug mode is enabled
- **THEN** the response uses FastAPI's debugging behavior

#### Scenario: An application declares global FastAPI dependencies
- **WHEN** dependencies are configured on the FastAPI application before startup
- **THEN** they apply to each versioned action and its OpenAPI schema
- **AND** they apply to versioned WebSocket connections before the action runs

#### Scenario: An application configures its OpenAPI metadata
- **WHEN** the FastAPI application's metadata is configured before startup
- **THEN** each versioned schema uses that metadata and its module major version
- **AND** versioned documentation pages use the application's Swagger and ReDoc settings
- **AND** a configured OpenAPI URL applies to each versioned schema and its documentation pages
- **AND** versioned applications work with supported FastAPI versions that do not provide the legacy `extra` attribute
- **AND** exception handlers configured or replaced before serving apply to versioned actions
- **AND** a synchronous or asynchronous handler registered with `REST.exception_handler` receives the typed exception and returns a response on both Boot and ASGI startup paths
- **AND** synchronous handlers run in a worker thread without blocking the event loop
- **AND** removing a default exception handler before serving retains FastAPI and Starlette's fallback behavior
- **AND** OpenAPI detects statically declared response statuses from the active server error handler, respecting FastAPI's handler registration order, specific handlers, and debug mode
- **AND** version-specific exception handlers can be overridden or removed without changing the parent application
- **AND** setting the OpenAPI URL to `None` disables each versioned schema and its documentation pages
- **AND** configured servers and automatic root-path insertion follow the application's settings without modifying its server list
- **AND** a custom `app.openapi` function sees the selected version's router, routes, version, servers, metadata, webhooks, OpenAPI version, and schema cache without changing the parent or another version
- **AND** reads and writes of the schema, Swagger, ReDoc, and OAuth redirect URL attributes inside that function use the selected version
- **AND** registering a webhook in a version changes only that version's webhook list, whether registration happens directly or inside its OpenAPI callback
- **AND** versions without local webhook changes inherit replacement parent routers even when both route lists are empty
- **AND** a proxy root path from ASGI or the application applies to action routes, documentation URLs, and OpenAPI servers
- **AND** `Request.url_for()` follows FastAPI's first-match behavior when route names occur in multiple mounted majors

#### Scenario: An application configures native FastAPI behavior
- **WHEN** the application or its routers configure middleware, lifespan, exception handlers, dependencies, or OpenAPI
- **THEN** versioned actions preserve the applicable FastAPI behavior and module lifecycle
- **AND** HTTP and WebSocket actions share application state and extra configuration with the FastAPI app
- **AND** replacing the parent application state is visible to actions unless the version overrides its own state
- **AND** replacing or removing parent application `extra` is visible unless the version overrides its own `extra`

#### Scenario: An application configures a default router handler
- **WHEN** an HTTP or WebSocket request does not match a route under a module's versioned prefix
- **THEN** the FastAPI router's configured default ASGI handler handles the request
- **AND** replacing that handler while the application is running affects subsequent requests

#### Scenario: An application registers FastAPI startup and shutdown events
- **WHEN** the application or an included router registers startup and shutdown handlers
- **THEN** startup runs after module activation and route registration
- **AND** shutdown runs before module cleanup
- **AND** failed startup releases module resources and removes registered routes
- **AND** lifespan state from included routers is available to versioned actions through the request
- **AND** routers included directly in a version run their lifespan inside the parent lifespan and expose their state only to that version
- **AND** a server without ASGI lifespan state can run startup and shutdown when the application and its routers yield no state

#### Scenario: An application configures router defaults
- **WHEN** the application configures its default response class, additional responses, or operation ID generation
- **THEN** versioned actions and their OpenAPI documents use those defaults
- **AND** an explicitly configured server-error response replaces the default description
- **AND** a route-specific response overrides the application response following FastAPI semantics for numeric and string status keys
- **AND** automatically documented statuses retain the applicable explicit `4XX`, `5XX`, or `default` response schema and description, including statuses found in dependencies
- **AND** a detected status matching the action's primary status retains its native primary response schema
- **AND** determining the primary status does not evaluate a Python response class initializer's deferred annotations during startup
- **AND** inspecting the initializer does not invoke a response class's metaclass attribute lookup
- **AND** an uninspectable response initializer does not prevent normal requests from running

#### Scenario: A service configures its FastAPI routes
- **WHEN** a service uses `@rest(tags=["prices"])` and a method uses `@rest.query(summary="Calculate price", tags=["quotes"])`
- **THEN** the method's supplied options replace the corresponding service options, except for dependencies
- **AND** service and method dependencies both run when both are supplied
- **AND** an empty or `None` method dependency list does not remove service dependencies
- **AND** nested HTTP and WebSocket actions retain all enclosing service dependencies, in outer-to-inner order, even when their own dependency list is empty or `None`
- **AND** Core dependencies declared in service or method options use the owning module's settings and providers, retain native request dependencies and overrides, and close yielding resources after the response
- **AND** native route security dependencies and their later overrides resolve nested Core dependencies with the owning module's settings while retaining OAuth scopes and OpenAPI security
- **AND** supported FastAPI security schemes, credentials, OAuth forms, and scopes are importable from the REST interface as the original FastAPI objects
- **AND** native request parameter markers can be imported from the REST interface without importing FastAPI directly
- **AND** route authorization and its action share their module-owned context and release it after the response
- **AND** actions used as route dependencies resolve module settings without exposing them as request parameters, and service methods remain bound to their service instance
- **AND** a method dependency can be overridden through its service class in Python, HTTP and WebSocket; inherited and static actions retain class-visible overrides
- **AND** options absent from the method are inherited from its nearest enclosing service
- **AND** `status_code` and `response_class` may be configured on a service or query and overridden on a method
- **AND** explicit `None` clears an inherited status or response class while an omitted value inherits it
- **AND** Query response settings apply when combined with an explicit GET path
- **AND** `@rest` and `@rest.query` remain valid without arguments

#### Scenario: An action configures its FastAPI route
- **WHEN** an action configures its route metadata, dependencies, schema visibility, callbacks, or OpenAPI extensions
- **THEN** its HTTP route and generated OpenAPI preserve the equivalent native FastAPI behavior
- **AND** response serialization controls apply to the action's return annotation without requiring a separately declared response model
- **AND** for a return annotation combining a FastAPI Response with data, the data alternatives determine response validation and OpenAPI while Response objects pass through
- **AND** `Response | None` permits no-body statuses while a JSON response retains its null schema
- **AND** this also applies to ordinary and generic type aliases, preserving their type arguments and `Annotated` metadata
- **AND** a Response alternative may itself be an alias or a chain of aliases
- **AND** generic identity aliases may wrap a Response or the entire union, including repeated uses of the same alias
- **AND** a union member may be an alias containing both Response and data types, including a generic alias
- **AND** a generic type parameter specialized to Response is treated as a Response alternative
- **AND** nested generic aliases preserve their type arguments, including reordered arguments, and a data alternative can use a recursive alias
- **AND** action-specific configuration does not alter other routes
- **AND** WebSocket route names and dependencies retain their native behavior

#### Scenario: An application configures routing and OpenAPI visibility
- **WHEN** the application configures slash redirects, content-type validation, tags, deprecation, schema visibility, callbacks, or webhooks
- **THEN** versioned actions preserve those settings and document the applicable callbacks and webhooks
- **AND** a configured FastAPI route class handles each versioned HTTP action

#### Scenario: An application updates OpenAPI metadata during startup
- **WHEN** startup changes the FastAPI title, description, contact, or other OpenAPI metadata
- **THEN** versioned OpenAPI reflects those settings before its schema is generated
- **AND** metadata explicitly set on a versioned application remains independent

#### Scenario: A REST action streams an iterator over HTTP
- **WHEN** a REST action returns an iterator with a declared item type
- **THEN** FastAPI streams JSON Lines and documents the item type in OpenAPI
- **AND** the action's dependencies remain available while the iterator is open
- **AND** a yielding service field remains available while a coroutine-returned iterator is consumed, closes without an exception on success, and receives streaming or background failures
- **AND** a direct coroutine action returns an existing iterator unchanged when it has no yielding dependency
- **AND** a direct coroutine action that resolves a yielding dependency and returns an async iterable raises a FastSprout error and closes the dependency
- **AND** disconnecting closes both the iterator and its invocation resources
- **AND** a synchronous iterator with `close()` is closed after completion, disconnect, or cancellation

#### Scenario: An interface action declares a stream through a type alias
- **WHEN** an action's return annotation aliases a parameterized iterator type
- **THEN** the common action contract identifies its item type
- **AND** REST streams and documents that item type
- **AND** a background-task failure or cancellation reaches the action's yield dependencies before they close
- **AND** a dependency that suppresses such a failure follows FastAPI's response error behavior

#### Scenario: A REST stream consumes another action stream
- **WHEN** a REST stream fully consumes a nested action stream before its response completes
- **THEN** the nested action's dependencies close when that stream finishes
- **AND** they are not kept open until the response's background tasks finish

#### Scenario: A decorator starts an independent task
- **WHEN** a decorator starts a task that consumes an action stream after the REST response completes
- **THEN** the task's dependencies close when its own stream finishes
- **AND** it does not register resources on the completed response

#### Scenario: A decorator reads the action in another task
- **WHEN** a decorator reads its action stream in a task and awaits the results for the REST response
- **THEN** the action's dependencies remain available until response background tasks complete

#### Scenario: A decorator calls an action stream twice in sequence
- **WHEN** a decorator consumes one invocation before starting another in the same task
- **THEN** the first invocation's dependencies close before the decorator continues
- **AND** the second invocation receives its own dependency scope

#### Scenario: An outer decorator forwards a REST action stream
- **WHEN** a decorator outside the REST declaration yields the action's stream to the response
- **THEN** the action's yield dependencies remain open through response background tasks
- **AND** a background failure reaches those dependencies before they close

#### Scenario: A decorator invokes the action more than once
- **WHEN** a decorator consumes one action stream and then creates another for the response
- **THEN** the first invocation releases its dependencies before the second invocation

#### Scenario: An async action method yields a stream directly
- **WHEN** a REST-declared public facade or action-group method yields typed values
- **THEN** direct calls remain async iterators and REST streams those values
- **AND** the owning module's dependencies stay active until the iterator closes

#### Scenario: A generator function is exposed as an HTTP stream
- **WHEN** a standalone action or a function in an action group yields values synchronously or asynchronously
- **THEN** direct calls retain their iterator type and REST streams the values
- **AND** action dependencies and module ownership remain valid until exhaustion, close, or disconnect
- **AND** asynchronous dependencies are resolved before synchronous generator execution and close after the generator
- **AND** generator execution does not block the event loop
- **AND** a saved iterator cannot start after its module closes, and module shutdown closes an already suspended iterator

#### Scenario: An action chooses a native streaming response
- **WHEN** a REST binding selects FastAPI's `EventSourceResponse` or `StreamingResponse`
- **THEN** FastAPI streams the action's iterator using the selected response format
- **AND** application code can import `EventSourceResponse`, `ServerSentEventSchema`, and `StreamingResponseSchema` from `fastsprout.interfaces.rest`
- **AND** SSE is documented in OpenAPI
- **AND** SSE events retain their data, type, ID, and retry interval
- **AND** when an action returns a `StreamingResponse`, its dependencies stay open until sending completes or disconnects, and an async body with `aclose()` closes first
- **AND** when that body is an async iterable, its iterator is closed on disconnect, in the same task that iterates it, and a separately closeable body is also closed
- **AND** a directly returned async generator with an active cancellation scope closes in its iteration task on disconnect or cancellation
- **AND** context changes from a returned iterator reach background tasks when native FastAPI would expose them, without crossing concurrent requests
- **AND** a custom streaming response may leave its generator partially consumed for a background task, matching native FastAPI
- **AND** a closeable iterator remains available to background tasks until they finish or fail
- **AND** a closeable body is released even when sending headers or creating its iterator fails
- **AND** AnyIO cancellation reaches yield dependencies and does not interrupt asynchronous body or dependency cleanup

#### Scenario: An action handles a native WebSocket
- **WHEN** a REST action declares a WebSocket binding
- **THEN** FastAPI passes the connection to the action under its module's versioned prefix
- **AND** action dependencies remain active until the connection ends or disconnects
- **AND** native WebSocket subprotocol negotiation, binary messages, and close codes work unchanged
- **AND** `WebSocketException` is a `FastSproutError` that native WebSocket handlers can handle with its original code and reason
- **AND** exception handler registration follows the parent FastAPI middleware's build timing for HTTP and WebSocket requests
- **AND** REST rejects duplicate WebSocket paths and incompatible HTTP bindings
- **AND** invalid WebSocket route configuration raises `FastSproutError` with the FastAPI error as its cause
- **AND** unknown options on a WebSocket declaration raise `FastSproutError` instead of being silently ignored
- **AND** an HTTP generator is not automatically converted to a WebSocket

#### Scenario: An interface analyzes public action source
- **WHEN** an interface analyzes an action's available source for raised exceptions
- **THEN** shared source analysis identifies reachable raises and their handler context without executing the action or importing REST or another adapter
- **AND** functions retain their qualified names and source positions, including nested definitions and duplicate names

#### Scenario: Source declares native FastAPI HTTP errors
- **WHEN** an action's available source directly raises a statically identifiable FastAPI HTTPException with a literal or global constant status
- **AND** exception classes and statuses captured by a closure are read without executing the action
- **AND** arbitrary callable instances, dynamic attribute providers, and lazy module attributes are left unresolved without invoking attribute hooks
- **AND** raised existing HTTPException instances are inspected without executing custom properties or enum conversions
- **AND** an instance whose status is explicitly modified in the action is not documented from its initial value
- **THEN** its OpenAPI response documents that status without executing the action
- **AND** status constants include FastAPI constants, `HTTPStatus` members, and user-defined integer enum members without invoking custom conversions
- **AND** standard enum `.value` attributes are resolved without executing custom attribute access or properties
- **AND** plain class constants, including inherited ones, are read without invoking descriptors
- **AND** conditional status and raised-exception expressions document their statically known possible branches without evaluating the condition
- **AND** literal unpacked positional and keyword arguments are resolved without evaluating their values, while unknown statuses and statically conflicting arguments are not documented
- **AND** literal conditions exclude unreachable expression and statement branches, including the body of a loop with a falsy literal condition
- **AND** statements after conditionals that always terminate do not contribute responses
- **AND** valid HTTP statuses include redirects and success responses, not only errors
- **AND** HTTPException subclasses using the inherited constructor are recognized without running that constructor
- **AND** a direct HTTPException subclass whose zero-argument constructor only forwards a statically known status to `super().__init__` is recognized without instantiating the exception
- **AND** errors from native FastAPI dependencies, including nested and callable-object dependencies, are documented without executing them
- **AND** errors solely inside nested functions or caught try blocks are not presented as direct responses
- **AND** errors after an unconditional return, raise, break, or continue in the same block are not documented
- **AND** an unrelated exception handler does not hide an escaping HTTP error
- **AND** handlers follow Python's first-match order, including a handler that only re-raises
- **AND** a bare re-raise remains visible after earlier handler statements, unless an unconditional exit or replacement exception precedes it
- **AND** a named re-raise is documented when no reassignment or direct status change is visible, without executing handler code
- **AND** a re-raise in a reachable conditional handler branch is documented without evaluating the condition
- **AND** a direct assignment or deletion of the caught error's status before a re-raise prevents documentation of the original status
- **AND** unresolved handler types are treated conservatively
- **AND** a matching `except*` re-raise is not documented as a direct HTTP exception
- **AND** an unconditional return, break, continue, or new raise in a `finally` block replaces the earlier error, including when cleanup statements precede it
- **AND** explicitly configured response descriptions take precedence

#### Scenario: Documentation describes action exceptions
- **WHEN** an installed module provides generated documentation for its public actions
- **THEN** documentation and OpenAPI include statically resolvable exceptions and their configured HTTP statuses without executing the actions or requiring a source checkout
- **AND** shared action and source analysis belongs to Common; HTTP status interpretation belongs to REST
- **AND** changing a callable's runtime name does not prevent analysis of its original definition
- **AND** this also works when the installed module contains no readable Python source
- **AND** documentation belongs to the installed module version and is not reused for a different version
- **AND** unresolved dynamic exceptions are not presented as an exhaustive list
- **AND** cached source analysis is invalidated when its inputs change

#### Scenario: PATCH invokes its declared action
- **WHEN** an action is decorated with `@rest.patch`
- **THEN** REST registers a PATCH route that invokes that action directly
- **AND** REST SHALL NOT generate a PATCH action from PUT or GET

#### Scenario: Other interfaces reuse the same action contracts
- **WHEN** MCP, CLI, TUI, and events adapters include catalog and run alongside web
- **THEN** they register their declared tools, commands, basic input/result forms, and subscriptions from the same public actions
- **AND** no per-interface copies of the business implementation or duplicate input/output schemas are required

### Requirement: Terminal screens compose native actions

The TUI SHALL accept typed action references, reusable components and Textual widgets in the same layout. Authors SHALL be able to select a screen and keymap independently.

#### Scenario: Compose facades in a view
- **WHEN** Boot runs a TUI view that selects one or more facades from included modules
- **THEN** it resolves their public groups and actions from the active modules without requiring service constructors or forwarding handlers
- **AND** the view defines the application layout while Common supplies the command paths
- **AND** the TUI entry point accepts a view and rejects a standalone service as the application root

#### Scenario: Reuse the same action group across interfaces
- **WHEN** a view includes a nested ActionGroup containing actions and a DataS group
- **THEN** the TUI composes the group recursively and specializes DataS with CRUD controls
- **AND** switching between CLI and TUI preserves the business implementation, schemas, dependencies and module context
- **AND** list, detail and mutation components from the same DataS instance share selection and refresh automatically

#### Scenario: Run a CLI action interactively
- **WHEN** a user types `/stock forecast --quantity 3 --region South` in the default prompt
- **THEN** the TUI uses the same command path, completion, help, defaults and validation as CLI without requiring a second decorator
- **AND** it shows the result in history without opening a form for complete input
- **AND** missing required fields can be supplied interactively without losing valid input

#### Scenario: Compose an action directly
- **WHEN** a screen yields a function action or a service method from an included module
- **THEN** FastSprout binds it in its module context without a string identifier, forwarding method, facade export or view registration
- **AND** the component displays a no-input action's result, generates a validated form for a request schema, renders a list of records as a table and updates a stream incrementally
- **AND** mounting a screen never submits a mutation automatically
- **AND** closing the screen cancels its streams and releases dependencies

#### Scenario: Choose a presentation
- **WHEN** a view customizes the presentation of an action with a native widget
- **THEN** static checks identify incompatible inputs, result fields and component contracts without repeating the action signature
- **AND** changing the layout, styles or renderer leaves direct Python calls unchanged

#### Scenario: Display an image
- **WHEN** a view yields an image widget
- **THEN** it uses the terminal's supported graphics protocol or a character fallback
- **WHEN** an action returns or streams an image result
- **THEN** the history shows its description and a scrollable color preview
- **AND** invalid image data reports an error without closing the session
- **AND** ordinary strings remain text and never trigger file or network reads

### Requirement: DataS drives the terminal CRUD view

The TUI SHALL derive available controls, schemas and bulk operations from the selected DataS service and its enabled operations.

#### Scenario: Compose a whole service or individual operations
- **WHEN** a screen yields a DataS service
- **THEN** it provides a table with supported search, schema filters, sorting, pagination, row selection and bulk actions
- **AND** create, edit and delete use the service's configured operation contracts and refresh the view after success
- **AND** a screen can instead yield individual operations such as list, create and patch with the same validation and dependencies
- **AND** disabled or excluded operations cannot run through controls, prompts or shortcuts and are absent from help

### Requirement: Optional Vim keymap for terminal screens

The TUI SHALL support an opt-in Vim keymap and typed application shortcuts bound to action references.

#### Scenario: Declare shortcuts with string literals
- **WHEN** a view declares `BINDINGS` with key, action reference and label tuples
- **THEN** the key position SHALL use a single shared `Literal` type covering supported keys, chords and sequences
- **AND** mypy and Pyright SHALL accept `"f5"`, `"ctrl+s"` and `"dd"` and reject `"ctrl+unknown"` without requiring a type annotation or cast at the call site
- **AND** the framework SHALL NOT duplicate the allowed values in an enum, constants or a separate runtime list
- **AND** the footer and help SHALL show the active shortcuts after local overrides

#### Scenario: Navigate and change records
- **WHEN** Vim normal mode is active in a CRUD table
- **THEN** j/k move by row, h/l by column, gg/G jump to the first or last record and Ctrl+d/Ctrl+u scroll half a page
- **AND** / searches records, n/N move between matches, : opens commands and ? shows available bindings
- **AND** i edits, a adds, v selects records for bulk operations and dd requests confirmation before deleting the targeted records
- **AND** the status line shows the active mode and record position

#### Scenario: Edit text and customize keys
- **WHEN** a text field has focus
- **THEN** printable keys including dd enter text without triggering table actions and Escape returns to normal mode
- **AND** custom bindings appear in help and obey selection, confirmation and operation restrictions

### Requirement: Terminal components react to local state

The TUI SHALL use native Textual reactivity to connect typed action components without a global selection or a second state engine.

#### Scenario: Selection changes while a read is pending
- **WHEN** a user moves from row A to row B before the details for A arrive
- **THEN** only B's result or error appears in the linked panel
- **AND** clearing the selection clears the panel without calling the read action
- **AND** another instance of the same table keeps its own selection

#### Scenario: Save a record and refresh dependent views
- **WHEN** a create, update or delete action succeeds
- **THEN** the linked table refreshes with its current filters and sort order and retains the selected key if it still exists
- **AND** dependent details refresh or clear when the record disappears
- **AND** a failed save preserves form values and does not trigger a successful refresh

#### Scenario: Recover from a failed read
- **WHEN** a read is pending, returns no rows or fails
- **THEN** the view distinguishes loading, empty and error states and offers retry for a failed read
- **AND** validation errors identify their fields and the view never retries a write automatically

#### Scenario: Navigate between screens
- **WHEN** a user opens a detail screen and navigates back
- **THEN** the previous screen restores focus, selection, filters and scroll position
- **AND** unmounted components release subscriptions and tasks and ignore late results

#### Scenario: Resolve keyboard shortcuts by scope
- **WHEN** a focused widget, screen and application bind the same ordinary key
- **THEN** the most local active binding wins and help shows the effective shortcut
- **AND** conflicting bindings in the same scope identify the key and both targets before interaction

#### Scenario: Customize and test a screen
- **WHEN** an application supplies a Textual theme, styles or custom widgets
- **THEN** the screen retains the same action contracts, validation and lifecycle
- **AND** BaseTestTUI can drive the screen headlessly with Textual Pilot and verify interaction, results and cleanup

### Requirement: Adapter exposure can select capabilities
An adapter SHALL be able to expose a whole action group, a selected subset of its actions, or an individual use case. A capability SHALL support multiple interfaces. Pure public utilities SHALL remain ordinary local imports without mandatory remote execution wrappers.

#### Scenario: Web and MCP share selected capabilities
- **WHEN** a web application exposes a service subset and embeds an MCP interface for one of those capabilities
- **THEN** both interfaces can share the same active module runtime
- **AND** unrelated service methods and pure utilities are not automatically published

#### Scenario: A module is selected for only one adapter
- **WHEN** REST includes catalog and orders while MCP includes catalog only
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

#### Scenario: An action or service is declared as a dataclass
- **WHEN** a statically identifiable dataclass is also an action, action group, or service
- **THEN** the linter reports the invalid declaration regardless of decorator order or dataclass options, including inherited dataclasses
- **AND** FastSprout's action, interface and dataclass decorators reject the combination when it is visible to them
- **AND** dataclasses used for schemas and other data remain valid

#### Scenario: An action group has a subclass hook
- **WHEN** an action group inherits a class that requires arguments in its subclass hook
- **THEN** automatically adapting the group does not invoke that hook again
- **AND** later user-defined subclasses still invoke the hook normally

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
- **AND** a direct service action call after `async with Module(...)` is reported when the facade and service types are known
- **AND** the same check recognizes saved groups and bound actions when their assignments are unambiguous
- **AND** unknown or reassigned facade values are not guessed
- **AND** a test explicitly asserting the failure with `pytest.raises` remains valid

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

#### Scenario: Observe the native action result
- **WHEN** a service field or action dependency declares `Middleware(provider, on_result=observe)`
- **THEN** the existing dependency injector manages the provider, including overrides and cleanup
- **AND** synchronous observers receive the native result in reverse declaration order before cleanup
- **AND** generator actions signal normal exhaustion with `None` without buffering the stream
- **AND** failures and cancellation unwind yielding providers without running success observers

#### Scenario: A service declares middleware as a dependency field
- **WHEN** a service declares `audit = Depends(audit)`
- **THEN** each service action resolves that dependency for direct Python calls and interface calls
- **AND** the same resolved value is available as `self.audit` during the action
- **AND** a yielding dependency is entered and closed once around the action and its lazy results
- **AND** an adapter SHALL NOT execute the same dependency a second time

#### Scenario: Configure a dependency without publishing its routes
- **WHEN** an adapter selects B and `Boot(adapter, modules=(a,))` supplies its installed dependency A
- **THEN** only that host uses the supplied declaration of A and only B exposes routes
- **AND** an unused internal declaration fails before activation

#### Scenario: A service field uses a factory
- **WHEN** a factory explicitly declares an action group as its return type
- **THEN** discovery follows that group and registers its actions
- **AND** other function providers remain dormant until an action runs, including async request dependencies

#### Scenario: An explicit class dependency needs a request
- **WHEN** a service declares an ordinary class provider with `Depends(Provider)`
- **THEN** module discovery does not construct that provider
- **AND** an interface request resolves it with the current request
- **AND** class factories that construct nested action groups remain discoverable
- **AND** a configured provider override that produces a nested action group remains discoverable

#### Scenario: A nested invocation fails
- **WHEN** B calls A and A raises a public error or the request is cancelled
- **THEN** entered middleware unwinds in the defined order for both module boundaries
- **AND** each boundary runs its cleanup exactly once

#### Scenario: An eager nested action completes
- **WHEN** a service action calls another action with a yielding field dependency
- **THEN** the nested dependency closes before the outer action continues
- **AND** a dependency shared by a field and a parameter resolves only once
- **AND** a nested coroutine action cannot return an async iterable after resolving a yielding dependency

#### Scenario: An async action calls a synchronous action with an async field dependency
- **WHEN** an async function calls a synchronous action on a statically identifiable service with an async `Depends` field
- **THEN** Pylint reports the call before execution
- **AND** services supplied through statically identifiable `Depends` fields are recognized, including inherited fields
- **AND** a simple string forward reference is resolved statically without evaluating it
- **AND** an unresolved dynamic provider is not inferred from the field annotation
- **AND** async functions, bound async methods, and async callable instances are recognized when their definitions can be inferred
- **AND** synchronous providers and class constructors are not treated as async callable instances
- **AND** an independently invoked synchronous endpoint remains allowed

#### Scenario: An async callable is adapted for a synchronous caller
- **WHEN** a caller invokes the synchronous adapter from a running event loop
- **THEN** it raises a FastSprout error directing the caller to await the async function
- **AND** the async function is not invoked and the caller's loop is not blocked

#### Scenario: A synchronous caller invokes an async callable
- **WHEN** the caller has no running loop
- **THEN** the adapter returns the async function's result or propagates its error
- **AND** a supplied loop running in another thread can execute the function

### Requirement: Lazy consumption owns its required resources
Streams and lazy results SHALL remain lazy and retain required invocation resources until consumption completes, fails, or is closed early. The boundary SHALL preserve supported iterable forms and SHALL NOT make transaction boundaries depend on chunk boundaries.

#### Scenario: An action returns a service stream
- **WHEN** an action returns a service's async generator without resolving a yielding dependency
- **THEN** the caller receives the same generator object
- **AND** service field dependencies can use the outer action's arguments after it returns within the same module
- **AND** concurrent invocations retain their own arguments
- **AND** arguments are not inherited across module boundaries
- **AND** the decorated callable is a function returning an async generator, rather than an async generator function
- **AND** a separately declared stream remains available when a service also exposes a partially bound version

#### Scenario: An action stops a nested DataS stream
- **WHEN** an action consuming a DataS stream fails, is closed early, or its REST client disconnects
- **THEN** the nested stream and its dependencies close before the action's dependencies
- **AND** a failure reaches both dependency scopes without being replaced
- **AND** task-bound resources close in the task that acquired them
- **AND** completed nested streams without deferred work do not accumulate in a long-lived parent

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
