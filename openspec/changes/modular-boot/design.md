# Design

Implementation files with a shared responsibility belong in a named package:
Core dependency streams, Common source analysis, and REST exception analysis. Their tests follow the same grouping. This is an
internal layout change; public imports and runtime behavior stay unchanged.

## Context

See [proposal.md](proposal.md) for the migration scope and motivation. The five capability deltas retain the existing epic's requirements; they are not a claim that its runtime is implemented.

- Commit `0660a9b` provides the minimal module/facade declaration baseline and native service/use-case typing tests.
- The boot-contracts increment publishes the revised Adapterable, Bootable, and Hostable protocols and typing tests, replacing Boot.include/run(adapter). Its isolated source snapshot passes 11 Boot/modular tests, Ruff, Pylint, mypy, basedpyright, 100% Boot type completeness, and 13 import contracts. These checks establish the composition contracts, not runtime activation or automatic transport registration.
- The working tree also contains unaccepted Boot, DI, middleware, generator, documentation, and example prototypes. They are preserved outside the current code increment.
- Earlier reports of 313, 398, and 417 passing tests describe different prototype snapshots. The older 398/417 reports included the rejected Operation model. None establishes completion of the accepted runtime or actual remote execution.

## Goals / Non-Goals

**Goals:**

- Make this OpenSpec change the single requirements/progress record for epic #65.
- Keep the current contract increment small, structurally typed, and independent of runtime implementations.
- Preserve deferred requirements and their acceptance evidence without carrying obsolete completion claims forward.

**Non-Goals:**

- Implementing all roadmap phases during this migration or changing application code now.
- Selecting a remote transport, context serialization format, or provider-binding API before its own focused design step.
- Archiving the full epic while runtime, two-process acceptance, or later milestones remain incomplete.

## Decisions

### 1. Keep one epic and sequence explicit increments

One `modular-boot` change replaces the previous independent checklist. `tasks.md` distinguishes the verified local activation and composition from deferred interface and process milestones. Only the currently requested increment is authorized for implementation; recording a requirement in OpenSpec does not authorize executing it. This preserves the user's single-epic plan without bundling all capabilities into the current staged code.

Alternative rejected: retaining a root checklist alongside OpenSpec, which would create competing progress records and preserve contradictory archived APIs.

### 2. Separate declaration, activation, and application adapters

| Owner | Responsibility |
| --- | --- |
| Module declaration | Public facade and module-owned settings definition/configuration; imports remain passive. |
| Facade | Typed capabilities and explicit public domain exports. |
| Boot | Collect adapter-selected modules and their configured dependencies, coordinate shared module activation and native DI ownership, run adapters concurrently, and coordinate cleanup. |
| Adapter | Explicit module exposure selection, automatic registration of matching declarations, and concrete interface execution. |
| Existing core/actions/data/events | Their existing dependency, context, action, resource, and backend primitives. |

The accepted public composition is `adapter.include(*modules)`, `Boot(*adapters)`, and `await boot.run()`. Module inclusion belongs to adapters; Boot has no separate include operation. Adapter selection describes which modules that interface exposes; Boot collects these declarations and activates each shared module once per run. An adapter can expose a different module set from another adapter. The same module's invocation scopes remain isolated across requests and interfaces.

```python
modules = (catalog_module, orders_module)

api = REST()
api.include(*modules)
app = api.asgi(Boot(api))
```

Run the ASGI app with a Gunicorn ASGI worker. Each worker activates its own
modules through `Boot.action_scope` during FastAPI's lifespan. For adapters
that own their run loop, use `await Boot(*adapters).run()`.

An interface adapter exposes variadic `include`, a read-only selection of module declarations, and `async run_actions(actions)`. Boot starts the selected modules, asks Modular for their public bound actions, and passes those actions and their declarations to the adapter. `interfaces.common` reads signatures and declarations from native FastSprout actions, so individual transports do not inspect facades or resolve DI. Existing custom local callbacks can still use `__call__(host)` and the read-only `Hostable` contract. The host is not passed to interface adapters.

Modular supplies the owning package's major version on demand.
Installed metadata takes precedence over the nearest source `pyproject.toml`.
REST mounts one FastAPI sub-application per module and major under
`/api/{module}/v{major}`.
FastAPI generates Swagger, ReDoc, and OpenAPI for each mount.
A DataS service inherits `DataS[Entity]` and declares its settings once with
`config = DataS.options(...)`. An interface such as `@rest` exposes the
service's existing actions without taking ownership of DataS configuration.
An event binding explicitly identifies the event, the DataS operation, and how
the event payload supplies its arguments. The options signature supports
Pyright, mypy, Pylint, and editor completion.
Existing `DataSable` type annotations remain compatible when schema settings
are added.
A configured read DTO uses an explicit `DataS[Entity, ReadDTO]` result type.
For constructor overrides with different read types, the declared result type
covers each allowed type.
The `/api` prefix can be overridden. REST should retain native FastAPI request,
response, dependency, application, and OpenAPI behavior without duplicating
business actions. HTTP generator actions stream their results; WebSockets use
an explicitly written WebSocket action rather than converting a generator.
Public action and exception documentation is generated without executing actions
and travels with the module distribution. Source analysis can be cached, with
invalidation when its inputs change.

Boot starts the validated module dependency graph before adapters run concurrently. Normal completion of one adapter leaves the others running. Failure or cancellation stops the adapters before closing shared module resources; partial startup unwinds acquired resources. Readiness requires successful startup of the composition. Web and mounted MCP can also share a concrete ASGI application and the same activation.

Constructor composition and parameterless run replace the earlier generic `run(adapter) -> R`; they are not a second public entry path. Successful adapter and Boot lifecycle completion return None. Command results belong to the adapter; CLI integration must propagate failures rather than return an ignored exit result. Concrete CLI exit handling belongs to its adapter increment, without an aggregate Boot result API.

### 2.1. Declare interfaces on existing native actions

Interface decorators such as `@rest`, `@mcp`, `@cli`, `@tui`, and `@event` describe possible bindings on the existing action. They retain native signatures, schemas, help, direct calls, DI, and middleware. They do not select the deployment mode or start an interface. Concrete SDK imports belong to the selected adapter implementation, not to passive declaration inspection.

Interface decorators are ordered in source from top to bottom: `all_in`, `rest`, `web`, `grpc`, `cli`, `mcp`, `tui`, `events`. The Pylint rule checks the relative order of interface declarations on classes and functions, including aliases and method forms such as `@rest.query`. Other decorators do not participate.

A group can opt into REST once with `@rest`. It reuses native action wrapping without requiring a second decorator. `@rest.query` also declares the common read operation. Common derives names and
nesting from native groups, and reads the input signature without dependency
parameters. A transport-specific declaration can replace a generated binding
on one member.

```python
@rest
class ProductsService:
    repository: ProductRepository = Depends()

    @rest.query
    async def get(self, product_id: UUID) -> Product:
        return await self.repository.get(product_id)
```

REST uses the action name for standalone actions. Common derives kebab-case
segments from action names and service class names. It omits the required
`Service` suffix, so `ItemModelService` contributes `item-model`. Several
direct actions add their names as suffixes. The first required scalar business
parameter of a flat action is the URL key. Other scalars are query parameters.
Nested groups contribute name segments and keep scalar inputs in the query.
FastSprout uses kebab-case for action query arguments and respects aliases
declared with FastAPI's `Query`.
Common's operation semantics are transport-neutral. REST maps queries to GET
and unclassified commands to POST. An explicit
`@rest.get("/catalog/{product_id}")` on a member specifies its route.

A REST action may combine GET with Query. A PATCH route is declared on its
own action and executes that action directly. Automatic PATCH generation is
not part of this change.


An included module's public facade exposes its selected native capabilities and domain types. Ready adapters register only matching declarations reachable through that public surface. They derive endpoint/tool/command inputs, results, and descriptions from those action contracts. The TUI default is a basic type-driven input form and result view; richer custom screens need not be inferred automatically. Methods are not redeclared as facade operations, and public utilities remain ordinary local imports.

Local activation binds facade implementations through existing DI. Interface metadata and module selection do not add another DI registration path.

### 3. Keep explicit settings and reuse native DI

Boot.include was rejected because it creates a second module selection path with a different meaning. Do not retain it for internal modules or settings overrides, or replace it with a renamed registration method. Internal dependencies are resolved through the configured module dependency composition without automatically expanding adapter exposure.

Settings belong to the owning module. Module(Facade, settings) accepts an already constructed settings instance, with settings: S | None = None. It retains that exact instance; omitted settings remain None. Moduleable exposes the same optional value. There is no settings_factory or create_settings. The caller supplies required constructor arguments when creating settings. Module construction and adapter inclusion do not construct settings or start services, and Boot coordinates activation without receiving separate settings arguments or matching a global collection. The previous Boot settings parameter, facade-keyed map, sequence, and extra mapping protocol are rejected.

One shared module activation uses its module's configuration across its adapters. Independently configured declarations can receive different settings instances; reusing one declaration deliberately reuses its configuration without an implicit copy. Explicit test configuration belongs to module composition and must not require global environment mutation or forwarding settings through Boot/web. boot-contracts tasks 1.6 and 1.7 protect the module/Boot boundary and implement optional module-owned settings instances; task 1.8 adds passive provider configuration and verifies composition using native DI. Local activation and composition are recorded in tasks 3.2–3.3.

Provider bindings use an optional module-owned configure(injector: DependencyInjector) -> None callback and the existing dependency_providers mapping. Module and Moduleable expose the callback without running it during declaration or help. Boot activation will bind the supplied settings instance, invoke configuration on the activation-local injector, and resolve the public facade. The small boot-contracts increment verifies declaration and native DI composition separately from runtime activation. `module.provide`, injected facade fields, automatic ownership binding, lifespan handling, and the old Boot implementation remain prototypes rather than accepted extensions. No duplicate operation dispatcher or second dependency/context system is introduced.

Future runtime acceptance must cover direct service methods, aliases, individual use cases, saved methods after shutdown, context nesting, independent hosts, cancellation, and actual DataS lazy results. These behaviors belong to their pending tasks rather than to protocol-only completion.

Native group ownership follows instance identity. The binding must keep saved groups inactive after shutdown and avoid retaining unreachable groups or injectors. When an action-group decorator receives a slotted class without weak-reference support, it returns a weak-referenceable subclass automatically; instances retain the decorated class type and remain instances of the original class. The framework does not repeat subclass hooks while adapting the class, and later user-defined subclasses invoke those hooks normally. Already weak-referenceable classes retain their original identity. Instances created from the original class before decoration cannot be adapted retroactively.

Individual function actions have a separate ownership constraint: a class attribute or read-only facade property can expose the same function action from two independent activations. Saved actions invoked from one context must still select their respective owners. A binding around the action's call is insufficient when the action is injected as a dependency: its own arguments must be resolved inside the owner's provider scope, before the call starts.

### 4. Make package and export boundaries observable

Consumers install base provider packages and import explicit facade exports, including for typing. Hosts choose local runtime extras or a remote provider. Standard package metadata supplies names, versions, extras, and Python constraints. The package dependency tree declared in pyproject.toml is available from installed distribution metadata; Boot uses it to discover module dependencies via their registered entry points. Module declarations do not duplicate this tree. A package dependency identifies an installed dependency, not proof that its API is used, and does not alone select a local rather than remote implementation.

Current ownership discovery loads all installed facade entry points to match class identity, including unrelated ones. Importing such a facade executes its module's import code. Avoiding unrelated imports must be considered together with the existing requirement to support facade entry points that re-export a class from another package; matching import prefixes alone does not establish ownership.

Import-linter/Grimp should provide shared dependency information for boundary checks and optional graphs. Actual exported symbols need checking beyond a `.facade` path pattern. The current root configuration excludes typing-only imports from its general graph, so that setting alone is not evidence that cross-module TYPE_CHECKING boundaries are enforced.

### 5. Preserve later tooling as separate acceptance milestones

The CLI remains in Boot, using Typer and the `boot` object. Generation must deliver useful implementations, metadata-driven Python/layer/dependency selection, a lockfile, import checks, both CI providers, automatic standard Git/prek setup, and optional usable docs with assets. Validate it from an installed wheel in a clean project.

Documentation and graphs remain opt-in and independent of runtime startup. Settings references come from pydantic-settings-export. Graphs distinguish package declarations from observed use and share import data rather than introducing another parser.

Remote execution is accepted only after the same module artifact runs in two real processes with public context/errors and compatibility checks.

### Compose terminal screens from actions

The default Textual screen provides a command prompt below a scrollable history.
It reuses CLI command paths, completions, schemas and `__help__`. A CLI action
needs no second decorator to appear in this interactive mode. Keep explicit
`@tui` declarations for terminal-only actions. Boot owns one terminal at a time.

A view composes one or more facades from included modules. It can select
whole facades or individual public groups. ActionGroup is the unit of recursive
composition. DataS specializes that group with built-in CRUD controls.
A single service is a component inside the view. Boot activates the modules
once and resolves references against their active instances.

Proposed API:

```python
class Dashboard(View):
    def compose(self) -> ComposeResult:
        yield InventoryFacade
        yield SalesFacade


terminal = TUI(Dashboard, vim=True)
terminal.include(inventory_module, sales_module)
boot = Boot(terminal)
```

A custom layout can select specific groups and actions. Use `self.get(FacadeType)` to read typed fields from an active facade.
Bind keys to service methods by reference.

```python
class Inventory(View):
    BINDINGS = [
        ("a", ProductsService.create, "Add"),
        ("i", ProductsService.patch, "Edit"),
        ("dd", ProductsService.delete, "Delete"),
        ("f5", ProductsService.list, "Refresh"),
    ]

    def compose(self) -> ComposeResult:
        with Horizontal():
            yield self.get(InventoryFacade).products
            yield self.get(SalesFacade).orders
```

Use one shared `Literal` type for shortcut keys. Derive runtime validation
from that type. The footer and help display the effective bindings.

### Connect terminal components with Textual state

Reuse Common's action hierarchy for command paths. A view controls presentation
independently of command nesting. Native widgets, themes and bindings remain
available alongside generated components. Keep business actions free of UI code.

Use Textual reactive attributes, messages and the screen stack. Within a view,
link list, detail and mutation components from the same DataS instance.
Selection changes load the selected record. Clearing selection clears details.
Refresh related views after successful writes. Keep state local to the group
instance so two modules using the same service class cannot share selection.
Cancel obsolete reads and discard late results when selection changes.

**Deferred: context-based permissions.** A future TUI release will use the
current FastSprout `Context` to determine which actions appear in controls,
commands, shortcuts and help. Each invocation must check permissions against
the active context, even if the screen opened under a different context.
This work is outside the current TUI scope.

## Risks / Trade-offs

- A long epic backlog can be mistaken for permission to implement everything. Mitigation: task groups identify deferred phases; select one explicitly requested increment before code changes.
- Prototype or superseded contract test results can be mistaken for accepted behavior. Mitigation: distinguish verified declaration/composition protocols from pending runtime tasks and verify each increment independently of prototypes.
- Retiring the old checklist could lose unresolved requirements. Mitigation: map all former task groups to capability specs and phased tasks, including connection configuration, actual remote CI, and optional tooling.
- Broad typing or generated stubs can conceal an invalid public API. Mitigation: native precise contracts, structural fixtures, and positive/negative checks in both type checkers.
- Python 3.14 defers class annotations: reading only `vars(cls)` can miss public fields, while standard annotation inspection can execute annotation expressions even in string or forward-reference formats. An ownership implementation must account for type-only contracts and this observable behavior; the weak-registry experiment does not resolve that tradeoff.
- DataS installs guarded operations on each instance during construction. A stream ownership experiment that only changes class descriptors misses these instance-bound operations; it also needs to preserve existing disabled-operation behavior and lazy resource cleanup.
- Shared adapter selection can accidentally duplicate module resources. Mitigation: one activation per shared module in each Boot run, with tests for distinct invocation scopes and independent Boot instances.
- Interactive CLI, TUI, or stdio MCP adapters can compete for the same terminal. Mitigation: coordinate terminal/stdio ownership explicitly in those adapter increments rather than assuming every interface can independently own standard input/output.

## Migration Plan

1. Record the requirement deltas, decisions, current evidence, and phased task list here.
2. Validate every capability with OpenSpec's strict validator and confirm all original task groups have a destination.
3. Replace the config's legacy-checklist reference with this change's tasks/design/specs and remove the root checklist.
4. Commit this roadmap independently. Keep each runtime increment with its accepted behavior specification and verification.
5. For a subsequent requested code increment, use the apply workflow and recheck its exact staged result. Do not promote prototype checkboxes automatically.

No production deployment occurs in this migration. Planning rollback restores the prior config and removes the new change; the retired source checklist is backed up outside the repository during migration.

## Task Traceability

Plan archived the modular epic FST-65 and its related issues. The links below point to the original OpenProject work packages. Track progress in [the OpenSpec checklist](tasks.md).

| Existing task | OpenSpec destination |
| --- | --- |
| [Boot #72](https://openproject.3dcra.eu/work_packages/72), [settings/lifecycle FST-200](https://openproject.3dcra.eu/work_packages/200) | `boot` and activation/connection tasks |
| [Packaging FST-198](https://openproject.3dcra.eu/work_packages/198) | `modular` package resolution and runtime selection |
| [Facade FST-199](https://openproject.3dcra.eu/work_packages/199) | `modular` public API and `module-inspection` help |
| [Adapters FST-201](https://openproject.3dcra.eu/work_packages/201) | `boot` entry contract and `module-execution` interface exposure |
| [Middleware FST-202](https://openproject.3dcra.eu/work_packages/202), [context FST-203](https://openproject.3dcra.eu/work_packages/203) | `module-execution` |
| [Imports FST-204](https://openproject.3dcra.eu/work_packages/204) | `modular` public boundaries and graph input |
| [Compatibility FST-205](https://openproject.3dcra.eu/work_packages/205) | `modular` and two-process execution tasks |
| [Examples FST-206](https://openproject.3dcra.eu/work_packages/206) | Standalone A/B acceptance across capability specs |
| [Graph FST-207](https://openproject.3dcra.eu/work_packages/207), [docs FST-208](https://openproject.3dcra.eu/work_packages/208) | `module-inspection` |
| [CI FST-209](https://openproject.3dcra.eu/work_packages/209), [generator FST-210](https://openproject.3dcra.eu/work_packages/210) | `module-tooling`; automatic Git/hooks included |

## LLM-oriented code graph — proposed for 0.4.0

Extend the optional inspection work with a machine-readable view for navigating distributions, modules, facade exports, action/group contracts and their types. Preserve source locations and the provenance of each relationship. Declared package dependencies, public API/type relationships and observed source usage are separate edge kinds; installing a package does not prove a call occurs. Type annotations improve contract discovery but do not make dynamic Python calls statically complete.

Start with distribution and public-facade views. JSON is a candidate, not an accepted format; compare it with standard graph formats and reuse import-linter/Grimp and existing metadata. Investigate call-resolution coverage separately before choosing its scope. Graph inspection remains optional, reproducible, independent of docs, and does not activate modules or read secrets.

## Unified startup and project documentation

The application declares its modules in Python code. `fastsprout boot` selects the execution mode; users do not enumerate modules on the command line. Boot loads the application declaration, composes the module dependency graph and runs its selected interfaces under one Boot. Mode parameters are defined with pydantic-settings and consumed by Boot and the relevant interface. Business settings remain module-owned and available to that module's services and actions; business code does not depend on mode settings. REST starts its server without the application author writing an ASGI wrapper. Module declarations and business logic do not depend on Boot's command line or deployment mode. A worker is a separate process with its own activation and lifespan. The application can export a configured `Boot` instance and start it with `fastsprout boot run --application package.config:boot`, without a mode name or mapping. For named configurations, an existing mapping remains supported: `fastsprout boot run --application package.config:modes --mode name` selects an entry. Both options can instead be supplied by `FASTSPROUT_BOOT_APPLICATION` and `FASTSPROUT_BOOT_MODE`. A direct declaration rejects a supplied mode, and a mapping requires one. The selected Boot retains its existing shared activation and shutdown behavior. REST configurations use `Boot(Network(api), modules=(catalog,))` as a direct declaration or in the mapping. It runs the optional `before_start` callback once and replaces the CLI process with Gunicorn. Each worker creates its application and module scope from the selected declaration. `REST(configure=...)` configures native FastAPI routes and lifespan per worker. `FASTSPROUT_REST_BIND` and `FASTSPROUT_REST_WORKERS` configure the server independently of module settings.

Modules already accept a settings class or an explicit instance. Activation constructs the class and validates required values. Tests can pass an explicit instance. Actions, Service and DataS receive those settings through module-scoped dependency injection.

The same module and public facade are intended for a local monolith and a separately deployed service. A remote facade provider and transport are still future work; selecting a module on another process does not establish communication automatically. Complete the local monolith path first.

Optional project documentation combines generated API and configuration references with authored Markdown from the project and installed module packages. Generated files belong under `docs/generated/`; authored module content remains separate and survives regeneration. Public services and actions are documented by default when generating docs, with an opt-out. Reuse pydantic-settings-export for a combined environment example and settings reference, including selected modules' activated dependencies, without copying runtime environment or secrets. Dependency graphs remain independently optional.

The skill directs LLMs to the current project's generated references, module-authored guides, public facades, settings and dependencies. Project inventories come from generated documentation. The command syntax, service documentation opt-out, Markdown discovery and packaging mechanism remain open.

### Group interfaces by the resources they share

`Console(CLI(), TUI(Dashboard))` owns one terminal. The application
exports `boot = Boot(console, modules=(catalog,))`. The process
selects one interface at launch so help, completion and pipelines work
without entering a full-screen application.

`Boot(console, network, modules=(catalog, orders))` activates both modules
once per worker. Each group implements `InterfaceGroupable`. A group that
owns a process starts its workers before activation. A worker that also
runs sibling groups must be the only worker. Boot closes those groups
before releasing the modules. Private dependencies go in `internal=`. Network mounts REST, HTTP MCP and Web applications by
prefix through `HTTPMountable`. A native gRPC adapter implements `Listenable`
to own a separate port within the same lifespan. Native listeners require
one Gunicorn worker. `Messaging(Events())` owns broker subscriptions. Each activation creates a bus and provides it to the selected modules through dependency injection.
`Network(MCP())` mounts Streamable HTTP at `/mcp/`. `Console(MCP())` gives
the same tool registry exclusive access to stdio. Tools use the module name
and action hierarchy. A mount can narrow the network selection with
`include()`. The module key is attached once during discovery so all
interfaces receive the same bound action. Messaging maps a passive
`@event(EventType)` declaration to the public request signature and returns
handler results and errors through the broker's existing event state.
Boot owns module activation and cleanup across groups in each process.
