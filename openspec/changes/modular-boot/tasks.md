# Tasks

This is the progress record for epic #65. The verified local monolith uses adapter.include(*modules), Boot(*adapters), and parameterless run(). Individual change records contain acceptance evidence. Later groups are deferred increments, not permission to implement the entire roadmap.

## 1. Verified declaration and composition contracts

- [x] 1.1 Publish minimal module/facade declarations, structural protocols, public help, and native group/use-case typing without Operation or bind APIs; verified in commit 0660a9b and the Boot/modular regression suite.
- [x] 1.2 Publish structural Adapterable with read-only modules, variadic include, and async execution; Bootable has constructor composition and run() -> None without include; Hostable retains active/get with explicit exports.
- [x] 1.3 Verify independent structural composition, heterogeneous unpacked module selections, invalid modules/adapters, precise host access, and rejection of Boot.include and run(adapter) with both mypy and basedpyright.
- [x] 1.4 Verify the revised isolated contract source without unstaged runtime prototypes; 11 Boot/modular tests, Ruff, Pylint, mypy, basedpyright, 100% Boot type completeness, and all 13 import contracts pass; matching staging is tracked in boot-contracts task 1.5.

## 2. OpenSpec migration

- [x] 2.1 Record the five capability deltas, design decisions, task traceability, and deferred milestones; verified strict OpenSpec validation and complete coverage of former task groups #72 and #198-#210.
- [x] 2.2 Retire the separate root checklist and replace its config references with OpenSpec artifacts; verified the file is absent and no repository planning references still depend on it.
- [x] 2.3 Separate the epic roadmap from the boot-contracts code/spec increment under the same epic; verify that deferred planning stays outside the index and the contract source blobs remain unchanged.

## 3. Local Boot activation

- [x] 3.1 Settle module-owned provider composition using optional configure(injector) and the existing dependency_providers mapping, alongside Module(Facade, settings=None). The boot-contracts design and mirrored tests demonstrate typed group/use-case composition with independent explicit settings and passive declarations; 13 isolated Boot/modular tests, both checkers, lint, 100% type completeness, and all 13 import contracts pass. Runtime activation is recorded in 3.2.

  Settings and provider bindings stay in the module; boot-contracts tasks 1.6-1.8 specify and verify the boundary. Activation will bind the module's supplied settings and invoke configuration on its native injector before resolving the facade. This design does not complete Boot activation, resource lifetimes, or process separation.

- [x] 3.2a Implement typed local facade construction with module settings, native provider configuration, and constructor resource cleanup. See the local-module-activation change; action invocation ownership and saved-handle protection remain in tasks 3.4, 3.6, and 3.7.
- [x] 3.2b Integrate adapter-selected modules and module dependencies discovered from installed package metadata into host composition, without duplicating the dependency tree in Module; verify one activation for each shared module, internal providers without broader interface exposure, and no settings forwarded through Boot/adapters. This completes the remaining composition part of the original 3.2.
- [x] 3.2c Allow unused optional constructor parameters with type-only annotations without skipping or weakening dependency annotations. Verified evaluated and postponed optional unions, module settings injection, and explicit, implicit, and aliased dependency markers in constructor-annotations.
- [x] 3.3 Implement Boot(*adapters) and run() lifecycle with concurrent adapter execution; verify normal completion leaves other adapters running and failure, startup failure, cancellation, and shutdown stop adapters before shared resource cleanup.
- [x] 3.4 Activate each adapter-shared module once per Boot run while isolating invocation scopes and independent hosts. Verified shared facade identity, settings and resource counts across concurrent hosts and restarts, isolated requests, and module-owned action dependencies during facade construction. Tasks 3.4e and 3.4f track cross-module exports and internal dependency configuration separately.
- [x] 3.4a Isolate adapter tasks from an enclosing invocation's dependency cache, resources, and argument bindings; verified by the boot-adapter-invocation-isolation change.
- [x] 3.4b Resolve native action dependencies during facade construction using module providers and settings; verified by the module-startup-action-providers change.
- [x] 3.4c Verify shared and independent module activations across concurrent hosts and restarts; verified by the boot-independent-activations change.
- [x] 3.4c1 Verify explicitly supplied settings reach both constructors and actions in Service and DataS, including concurrent activations with distinct settings.
- [x] 3.4d Preserve module providers during resource cleanup while forwarding exceptions; verified by the module-cleanup-providers change.
- [ ] 3.4e Reject a group owned by module A when module B attempts to expose the same group as its own; allow B to call A's group through A's public facade.
  Annotated fields and bound methods reject re-exports; same-class instances and calls through A's facade retain their own settings. Property results without discoverable stored groups and non-weak-referenceable groups remain open.
  - [x] Bind a facade's stored, weak-referenceable private groups during activation without evaluating properties; reject re-export before first access and roll back ownership if activation fails.
  - [x] Preserve lazy properties on `Facade` subclasses that override inherited field annotations, including cached properties, while retaining ownership of previously cached groups.
  - [x] Avoid expensive static inspection on ordinary facade classes while preserving inherited, replaced, and shadowed properties and safe custom-metaclass lookup.
  - [x] Report directly constructed services in properties of statically identifiable structural facades passed to `Module`; retain stored properties and properties on `Facade` subclasses.
  - [x] Report class actions constructed by those properties or their statically identifiable factories, without rejecting stored actions or constructors with unknown identity.
  - [x] Follow unambiguous local aliases of constructed services in those properties; leave existing, reassigned, and cyclic values unresolved.
  - [x] Detect constructed services in reachable conditional returns and assignment expressions without looping on cyclic aliases.
  - [x] Detect services constructed by a plain synchronous factory in a structural facade property; leave generators, asynchronous and mixed-result factories unresolved.
  - [x] Detect the same case through standard static and class methods called on their class; leave instance receivers and other decorators unresolved.
  - [x] Report a service constructed by `functools.cached_property` on a structural facade as well as an ordinary property; keep the facade and service identities unchanged.
  - [x] Report a statically identifiable action or service shared through a structural facade's class attribute and exposed by a property. Leave instance overrides and dynamic attribute behavior unresolved.
  - [x] Report structural facade properties returning a statically identifiable module-level function action, including unambiguous aliases; allow managed facades and leave unknown decorators unresolved.
  - [x] Leave structural facade properties unresolved when module configuration may replace the facade instance, avoiding a false positive for custom providers.
  - [x] Retain the same property diagnostics when statically identifiable module configuration only registers providers for other dependencies.
  - [x] Leave configured facade diagnostics unresolved when an unknown facade metaclass can make another provider key match the facade.
  - [x] Leave facade property diagnostics unresolved when an unknown metaclass may construct a different facade instance, even without module configuration.
  - [x] Diagnose re-exports through `cached_property` with the same rules as ordinary properties, while allowing calls and non-action values.
  - [x] Diagnose statically identifiable property re-exports even without a return annotation, including properties overriding an inherited field annotation.
  - [x] Follow unambiguous local aliases in facade properties when diagnosing foreign actions or groups, without guessing reassigned values.
  - [x] Check reachable conditional and assignment-expression property results without repeated diagnostics.
- [x] 3.4e1 Reject re-exported weak-referenceable groups while allowing calls through the owning facade; verify separate group instances retain their own settings.
- [x] Bind stored public nested action groups to their owning module for direct calls as well as adapter exposure; verify settings, ownership, shutdown, cyclic references and failed-start rollback.
- [x] Bind stored public class actions inside action groups with the same ownership, settings and lifecycle as their containing module.
- [x] Bind action groups and class actions supplied by service `Depends()` fields to the module, including nested groups, shutdown and foreign-owner checks; publish a runnable example in the documentation.
- [x] Bind a group when it is accessed through an unannotated public facade field, before another module can re-export it through a property; keep properties lazy.
- [x] Bind a weak-referenceable group when it is read through a private facade field, and reject re-export through another facade while preserving calls through its owner.
- [x] Verify the linter detects re-exporting another facade's private group through a field or property without importing provider code. Runtime ownership of that private group remains open.
- [x] Report statically identifiable group re-exports between inline `Module(...)` declarations, while leaving undeclared facade classes alone.
- [x] 3.4f Allow independent hosts to configure an internal dependency without global mutation, an extra adapter, or exposing the dependency through the consumer's adapter; verify concurrent hosts use different settings.
- [x] 3.5 Validate missing dependencies and cycles before side effects, start dependencies first, and unwind in reverse order; tests cover absent distributions, missing local providers, cycles, and partial startup failure. Malformed entry-point handling is tracked separately in 3.5d.
- [x] 3.5a Report malformed dependency metadata as a FastSprout error before activation; verified by the boot-invalid-dependency-metadata change.
- [x] 3.5b Ignore unused ambiguous entry points while rejecting ambiguous selected facades and required implementations before activation; verified by the boot-unrelated-ambiguous-packages change in commit 10e1928.
- [x] 3.5c Verify dependency-first startup and reverse resource cleanup, including partial consumer startup failure. The separate module-composition increment covers normal shutdown, startup failure, and cancellation with its original error.
- [ ] 3.5d Handle malformed installed entry-point metadata without blocking unrelated modules or silently omitting required modules.
  Verified that unrelated damage does not block inline modules, and that required distributions with invalid metadata fail before activation. A directly selected facade with no readable ownership link remains unresolved. When a required distribution's entire entry-point file is unreadable, discovery cannot yet distinguish a module from an ordinary Python dependency.
  - [x] Isolate entry-point read errors for unrelated inline modules and report them for required module distributions before activation.
  - [x] Isolate an encoding failure during recovery from malformed entry points, while reporting it for a required distribution.
  - [x] Isolate a missing entry-point file during malformed metadata recovery, while reporting it for a required distribution.
  - [x] Isolate `SystemExit` from unrelated entry-point imports and report it as the cause of a FastSprout error for required entries, while preserving interrupts and cancellation.
  - [x] Report a failed contract load for a selected facade when the already-loaded entry point identifies that exact class; ignore unrelated failures and preserve the original cause.
  - [x] Isolate contract validation failures in unrelated packages, and report them with their cause when the package is required.
  - [x] Report errors reading a required implementation's contract with the package name and original cause, while preserving interrupts and existing FastSprout errors.
  - [x] Isolate distribution metadata I/O errors for unrelated modules and report them for selected or required modules before activation.
  - [x] Report later I/O and decoding failures while reading required dependencies and extras as FastSprout errors naming the distribution, before startup and with the original error preserved.
  - [x] Report I/O failures on later reads of a required ordinary distribution's entry points before startup, preserving the original error.
  - [x] Preserve already-read contracts when a later header read fails, so a selected module cannot be treated as inline and activated; keep unrelated encoding errors isolated.
  - [x] Reject a selected facade when a readable contract identifies it after an entry-point read failure. Do not infer a contract solely from the facade's installed source file.
- [x] Reject a directly selected facade when a damaged contract header still contains its exact module and qualified name, without importing unrelated malformed entries.
- [x] Detect a selected facade re-exported by an already-loaded module in a damaged contract without importing targets or invoking dynamic attribute hooks.
- [x] 3.5e Reject an unclosed required FastSprout entry-point header with trailing text when no contract is readable, without blocking unrelated modules or confusing similarly named entry-point groups.
- [x] 3.5f Report an unclosed contract or implementation header in a required package even when another contract entry is readable.
- [x] 3.5g Reject module entry-point headers with trailing text in required packages, including when another contract entry is readable, without blocking unrelated modules.
- [ ] 3.6 Protect saved group methods and functions, aliases, individual use cases, and old facade handles after shutdown/restart; verify rejection occurs before new dependencies are resolved and instances of the same group class retain their own settings.
  Installed A/B wheels verify that restarting Boot reloads A's settings and leaves both previous facades unusable for their actions. Structural property actions and non-weak-referenceable groups remain open.
  Nested groups returned by action-group properties bind on access without evaluating their getters during startup.
  A facade property returning a coroutine from an unbound action loses its module context when awaited, including after shutdown. The behavior must be resolved without silently changing coroutine identity.
  - [x] Bind a shared function action declared as a structural facade's class field to that facade's module, preserving independent settings and rejecting re-export or calls after shutdown.
  - [x] Preserve interface declarations when a separately declared function action is assigned to a facade or action group; verify REST routes and streaming dependencies.
  - [x] Bind an annotated structural facade instance field containing a standalone function action to its module; restore the field after failed startup and retain module providers during resource cleanup.
  - [x] Reject a saved private group after shutdown even if the owning facade never read it.
  - [x] Prevent dependency resolution during a closed facade property read from using the caller's module, while keeping plain metadata readable and restoring the caller's context.
  - [x] Bind a class action stored privately on a structural facade instance and exposed through a property without evaluating the property or changing the action's identity. Preserve foreign private references and roll back ownership after failed activation.
  - [x] Bind groups and class actions returned by service properties on access, preserving identity, module settings, cached properties and foreign ownership checks. Keep property getters lazy and resolve their dependencies in the owning module.
- [x] 3.6a Report a statically identifiable direct service action call after its `async with Module(...)` context has closed; leave unknown or reassigned facades to runtime checks.
- [x] 3.6a1 Recognize saved service groups and bound actions after the same context closes, without guessing reassigned aliases.
- [x] Reject access to a public unannotated group through a closed facade, whether or not the group was accessed before shutdown.
  - [x] Bind existing private weak-referenceable groups in ordinary instance dictionaries or slots on structural facades without evaluating properties or custom field access; preserve foreign owners and roll back failed activation.
- [x] 3.7 Preserve lazy and streaming resource lifetimes using existing scopes; test completion, early close, failure, cancellation, pending consumption after shutdown, and actual DataS lazy results.
  Verified SQLite query and bulk stream cleanup, including suspended streams at Boot shutdown, against the installed framework wheel on Python 3.12–3.14. The task-affine worker regression tests cover exhaustion, explicit close, and abandoned iteration without expected failures. Rerun installed-wheel checks when changing the stream boundary.
  Async stream exhaustion now catches bare `StopAsyncIteration` without rebuilding an unrelated exception group. Both SQLite DataS transformation paths preserve the original mixed cancellation/failure group for cleanup and the caller.
  Unstarted synchronous and asynchronous REST service iterators reject consumption after module shutdown without resolving further dependencies. The installed wheel passed this and the DataS and suspended-stream lifecycle tests on Python 3.12–3.14. The separate synchronous adapter deadlock case remains open under 3.7v2.
  - [x] Forward values sent to async generators through the dependency and isolation boundaries, including after a consumer error; retain resource cleanup and public action typing.
- [x] 3.7a Verify a synchronous iterator propagates the original consumer error during streaming.
- [x] 3.7b Keep dependency-injector imports within the repository's module-size limit without changing resolution behavior.
- [x] Report missing dependency-provider arguments as FastSprout errors compatible with `TypeError`, without replacing errors raised inside providers.
- [x] 3.7c Verify a real DataS query releases its SQLite session after adapter failure or cancellation, and rejects consumption after shutdown.
- [x] 3.7d Reject an unbound DataR stream signpost with a FastSprout error while preserving TypeError compatibility.
- [x] 3.7e Report invalid Data query parameters as FastSprout errors while preserving TypeError and ValueError compatibility.
- [x] 3.7f Report invalid SQL query and join declarations as FastSprout errors while retaining TypeError compatibility.
- [x] 3.7g Report invalid CRUD query and join fields as FastSprout errors while retaining TypeError and AttributeError compatibility.
- [x] 3.7h Report invalid CRUD configuration and disabled operations as FastSprout errors while retaining built-in exception compatibility.
- [x] 3.7i Report invalid CRUD writes, cyclic payloads and missing related entities as FastSprout errors while retaining built-in exception compatibility.
- [x] 3.7j Report invalid SQL entity, source and primary-key declarations as FastSprout errors while retaining built-in exception compatibility.
- [x] 3.7k Report missing or ambiguous SQL results and invalid ability configuration as FastSprout errors while retaining SQLAlchemy and built-in exception compatibility.
- [x] 3.7l Report invalid DTO projections, derivations and writes as FastSprout errors while retaining built-in exception compatibility.
- [x] 3.7m Report field visibility and missing-value errors as FastSprout errors while retaining AttributeError compatibility.
- [x] 3.7n Report invalid DTO declarations, construction and field access as FastSprout errors while retaining built-in exception compatibility.
- [x] 3.7o Report invalid workflow inputs and missing branches as FastSprout errors while retaining built-in exception compatibility.
- [x] 3.7p Report invalid test phase annotations as FastSprout errors while retaining TypeError compatibility.
- [x] 3.7q Use a FastSprout value error inside identifier validation while preserving Pydantic validation errors.
- [x] 3.7r Report unavailable LazyAwait special attributes as FastSprout errors while retaining AttributeError behavior.
- [x] 3.7s Report event bus and in-memory broker configuration and lifecycle errors as FastSprout errors while retaining built-in exception compatibility.
- [x] 3.7t Report repeated test database context entry as a FastSprout error while retaining RuntimeError compatibility.
- [x] 3.7u Run async callables on an inactive loop without using an exception for control flow.
- [x] 3.7u1 Run async callables from a worker thread without an event loop.
- [x] 3.7v Adapt async callables for synchronous callers without a running event loop, propagating results and errors. An explicitly supplied loop running in another thread remains supported.
- [x] 3.7v1 Recognize callable instances with an async `__call__` when adapting async callables to a synchronous interface.
- [x] 3.7v2 Reject synchronous invocation of async callables from a running event loop with a FastSprout error directing the caller to await the function; do not invoke the coroutine or block the loop.
- [x] 3.7w Preserve ValueError compatibility for invalid step declarations and cases while reporting FastSprout errors before the pytest boundary.
- [x] 3.7x Preserve the first validation error when a later part of a step format is malformed.

## 4. Facades, imports, and local B -> A

- [x] 4.0 Reject business actions declared as facade methods at runtime and in the module boundary linter. Keep separately implemented actions and services exposed as facade fields; migrate existing examples and tests to this contract.
  REST typing fixtures expose synchronous and streaming actions through groups rather than facade methods.
- [x] 4.0a Migrate Boot action delivery, context and suspended-stream tests, and modular group-settings and resource-cleanup tests to separate facade action fields. Verify settings, concurrent contexts, stream lifetime and cleanup remain covered.
- [x] 4.0b Migrate concurrent resource, shared-context, group-resource and DataS stream-lifetime tests to separate facade actions or groups; preserve their resource ownership and cleanup checks.
- [x] 4.0c Migrate action provider override and class-action ownership tests to separate facade actions, preserving module settings and dependency isolation checks.
- [x] 4.0d Check class-method dependencies on an exposed action group: `Depends(Group.method)` currently resolves a different group instance from the one exposed by the facade. Preserve intended dependency and cleanup behavior when migrating the facade dependency tests.
- [x] 4.0d1 Preserve each receiver when two instances of the same group resolve a method dependency within one invocation; do not reuse the first instance's cached result for the second.
- [x] 4.0d2 Resolve an unbound group-method dependency called from a different group to the appropriate exposed instance without guessing when several instances match.
- [x] 4.0d2a Resolve an unbound async group-method dependency against the unique exposed group, honoring explicit providers and rejecting ambiguity.
- [x] 4.0d2b Resolve an unbound synchronous group-method dependency against the unique exposed group while preserving Python method and decorator behavior.
- [x] 4.0d2c Resolve an unbound synchronous generator dependency against the exposed group and preserve yield-resource cleanup and caching.
- [x] 4.0d2d Resolve an unbound async generator dependency against the exposed group, including async construction and yield-resource cleanup.
- [x] 4.0d3 Resolve dependencies captured from methods in the same class body against the actual receiver, including unowned groups, separate instances, and generator cleanup.
- [x] 4.0d3a Resolve async methods and async generators captured in the same class body against the current receiver, preserving individual action declarations, resource cleanup, overrides, and independently used functions.
- [x] 4.0d3b Resolve synchronous methods and generators captured in the same class body against the current receiver while preserving enclosing arguments, caching, and generator lifetimes.
- [x] 4.0d3c Distinguish an explicitly supplied `None` receiver from an inherited invocation receiver when resolving a same-group dependency.
- [x] 4.0d3d Resolve a same-group dependency past unrelated methods without invoking them.
- [x] 4.0e Preserve decorator order when a separately declared async generator is exposed through a facade. Verify nested-stream dependency and background-cleanup ordering.
- [x] 4.0f Verify imported exception constructors against their loaded source. If verified source is unavailable, do not infer a status; a changed `__wrapped__` or unavailable `inspect.getsource` alone does not invalidate verified source.
- [x] 4.0g Preserve outer generator decorators without resolving an already-injected stream twice, while still resolving dependencies explicitly declared by a decorator.
- [x] 4.0h Bind exposed group actions to their module, reject forwarding them to another module, and release their ownership when activation fails. Support groups with `__slots__` without requiring `__weakref__`.
  - [x] Automatically add weak-reference support when an action-group decorator receives a slotted class; preserve ordinary class identity, ownership, cleanup, and subclass hooks.
  - [x] Verify the existing diagnostic and private-field handling for instances created from the original slotted class instead of the decorator's returned subclass.
  - [x] Report unsupported variable-sized group layouts as FastSprout errors compatible with `TypeError`, without replacing errors raised by user metaclasses.
  - [x] Reject dataclasses as actions, groups, or services in the linter regardless of decorator order; reject the combination in FastSprout decorators when it is visible to them, while keeping data schemas valid.
  - [x] Release a facade's field and lazily accessed property groups after its own startup fails, while retaining ownership during resource cleanup.
  - [x] Avoid cleanup errors when groups are collected during rollback or two rollbacks run concurrently.
  - [x] Serialize group ownership claims and cleanup so concurrent modules cannot both claim a group or erase its new owner.
- [x] 4.0h1 Bind exposed methods of weak-referenceable groups, including decorated and partial actions, and roll back ownership after a failed activation. Slotted groups remain in 4.0h.
- [x] 4.0i Migrate the nested module context isolation example to a separately declared action.
- [x] 4.0j Migrate the undeclared-module dependency check to a separately declared action.
- [x] 4.0k Keep concurrent resource and stream cleanup tests independent of facade action methods.
- [x] 4.0l Migrate facade settings, concurrent host, and cross-module injection tests to separate action groups while preserving structural facade coverage.
- [x] 4.0m Verify a slotted structural facade can expose an action group without weak-reference bookkeeping.
- [x] 4.0n Test public-action version metadata using a separately declared action.
- [x] 4.0o Use separate action groups in the direct-module and adapter examples.
- [x] 4.0o1 Declare Service B's action as a facade field without a forwarding constructor; verify the installed-module flow still resolves its implementation.
- [x] 4.0p Keep negative facade-action regression cases testable while enforcing the facade-action lint rule on project code and tests.
- [x] 4.0q Reject public and private facade action methods at activation and report statically detectable declarations in the module boundary linter; keep separately implemented facade fields valid. Cross-group method dependencies are covered by 4.0d2.
- [x] 4.0r Move standalone REST examples' actions out of facade methods. Keep their HTTP paths and runnable behavior, including streams and WebSockets.
- [x] 4.0r1 Keep the REST testing example's action outside its facade and let the nested-routing and CRUD examples and REST integration tests construct facade fields automatically. Verify the examples execute with their existing HTTP behavior.
- [x] 4.0s Reject a foreign standalone async generator re-exported as an unannotated facade field, including non-callable stream descriptors.
- [x] 4.0t Expose a separately declared async generator through a facade field without implicit method binding. Preserve module settings, ownership, stream cleanup and repeated interface declarations for inherited and structural facades.
- [x] 4.0u Expose standalone synchronous actions and generators as facade fields without implicit method binding. Preserve module settings, ownership, direct calls and repeated declarations for structural facades.
- [x] 4.1 The installed A/B examples expose a native pricing group, an individual quote action, their contracts and schemas, the minimum quantity, typed rejection reasons, a native quote event, public errors, and the pricing utility. Public imports, help, and valid and invalid calls were checked on Python 3.12–3.14.
- [x] 4.2 Execute a real B -> A business flow through the provider's facade with native DI. Installed wheels verify price calculation, customer budget and module limit validation, and shared invocation identity.
- [x] 4.3 Enforce actual public exports for flat and nested module packages, including TYPE_CHECKING; verified source locations for private imports in a generated project using the installed plugin and import-linter.
- [x] 4.3a Report statically detectable cases where module B exposes module A's action group as B's own; verified that the installed plugin flags the assignment without rejecting legitimate calls through A's facade.
- [x] 4.3b Recognize assigned aliases of the action decorator when checking module capability ownership.
- [x] 4.4 Keep business code independent of transport and deployment mode; Service B calls Service A through its facade and verifies an ordinary public utility without activating it. The example's import contracts enforce the public path.

## 5. Context and middleware — deferred

- [x] 5.1 Integrate native Context and dependency scopes across nested B -> A calls; verify context identity and cache isolation for concurrent requests and independent hosts, with cleanup after errors and cancellation.
- [x] 5.2 Add middleware around native groups and individual use cases with defined ordering and result/error access; test nested ordering and exactly-once cleanup, including failures and cancellation.
  - [x] Resolve a service's `audit = Depends(audit)` for direct and REST calls, expose its value through `self.audit`, and keep yielding dependencies open through generator actions without duplicate execution.
  - [x] Verify that an action error reaches and closes yielding service dependencies in reverse order across module facades, for direct and REST calls. Verify nested cancellation also closes dependencies in reverse order for direct and REST calls.
  - [x] Resolve request-dependent service fields separately for nested actions with both default caching and `use_cache=False`, retaining native request inputs, lifecycle, overrides, and per-action cleanup.
    Nested fields share cached native dependencies within an action, close yielding dependencies before the caller resumes, and retain the original request. Tests cover concurrent actions, errors and cancellation, HTTP and WebSocket validation, request bodies, module settings, overrides, and synchronous and asynchronous providers.
  - [x] Forward enclosing arguments through intermediate standalone actions to nested service fields, including streams consumed inside the enclosing action; preserve standalone dependency and module isolation.
  - [x] Keep `field: Provider = Depends()` dormant during module discovery for ordinary non-group class providers, including constructors that need the current request. Preserve nested groups and class factories.
  - [x] Keep ordinary explicitly selected class providers dormant as well, while preserving class factories that construct nested groups.
  - [x] Demonstrate a request-aware class dependency on a REST service in the runnable examples and generated documentation.
  - [x] Defer annotated service dependencies until invocation. Discover nested groups from factories with an explicit action group return type.
  - [x] Report statically identifiable group factories without their concrete return type; avoid guessing when factories cannot be inferred.
  - [x] Discover groups returned by factories whose local return type is a forward reference, including their REST routes.
  - [x] Read factory closure values without disassembling dependency providers on every invocation.
  - [x] Resolve quoted factory return types with postponed annotation evaluation.
  - [x] Discover groups returned with `Annotated` factory return types.
  - [x] Validate nested `Annotated` group factory return types without false diagnostics.
  - [x] Demonstrate a nested service created by a typed dependency factory in the REST examples.
  - [x] Report statically identifiable calls from an async action to a synchronous action of the same service when the service has an async field dependency.
  - [x] Recognize async callable instances and bound methods used as service field dependencies in the same static check, without rejecting synchronous providers or class constructors.
  - [x] Report the same invalid call from any async function when the target service instance can be inferred statically.
  - [x] Recognize service instances supplied by statically identifiable `Depends` fields, including inherited fields, without guessing dynamic providers.
  - [x] Resolve simple string forward references on those dependency fields without evaluating annotations.
  - [x] Close a nested action's yielding field dependency before the outer action continues for eager results.
  - [x] Reject a direct coroutine action that returns an async iterable after resolving a yielding dependency; close its resources and preserve the original iterable. Managed REST responses and generator actions retain their resources through consumption.
  - [x] Report statically identifiable direct calls that return an async iterable after resolving a yielding dependency, without rejecting managed REST streams. The direct-call lint cases and managed REST stream tests passed in the full 5,407-test run with 100% coverage.
  - [x] Report direct calls with an omitted yielding parameter when a decorated coroutine returns a statically identifiable async generator; respect explicit arguments and leave dynamic calls unresolved.
  - [x] Recognize yielding dependencies declared with `Annotated` on direct function and service calls, respecting explicit arguments and dependency-marker precedence without guessing unknown metadata.
  - [x] Follow statically resolvable PEP 695 and legacy `TypeAlias` dependency annotations through nested generic aliases, quoted references, imports and re-exports, without importing provider code or guessing cyclic and shadowed names.
  - [x] Recognize implicitly assigned type aliases for both dependency annotations and stream return types, including generic aliases and re-exports; do not guess reassigned names.
  - [x] Recognize a returned async generator across multiple explicit return branches without guessing mixed or unknown return values.
  - [x] Recognize a returned async generator saved to a uniquely assigned local name without guessing reassigned values.
  - [x] Recognize declared async iterable return types even when the stream source is dynamic, while ignoring synchronous iterator types.
  - [x] Recognize async iterable return types wrapped in `Annotated`, including nested annotations, and enable the direct-call diagnostic in generated projects.
  - [x] Recognize quoted async iterable return types without guessing malformed, unrelated, or locally shadowed annotations.
  - [x] Recognize local PEP 695 aliases that declare `Annotated` async iterable return types, including forward, nested and quoted aliases and generic item types, without following recursive aliases indefinitely.
  - [x] Resolve type arguments through nested local generic aliases, including `Annotated[T, ...]`, while keeping non-stream arguments and unsupported variadic substitutions unresolved.
  - [x] Follow PEP 695 aliases through statically resolvable imports and re-exports, including module attributes and generic aliases; leave missing and cyclic imports unresolved.
  - [x] Resolve repeated generic aliases in their caller's type-argument scope while stopping recursive alias cycles.
  - [x] Recognize statically identifiable streams in legacy `typing.TypeAlias` declarations, including imports and re-exports.
  - [x] Resolve legacy generic alias arguments declared with local `TypeVar`, including nested aliases and multiple parameters, without treating `Annotated` metadata as a parameter.
  - [x] Apply the same check to bound and unbound service methods, accounting for the receiver and explicit dependency overrides.
  - [x] Recognize an async generator returned from another method of the same service.
  - [x] Recognize yielding dependency functions, bound methods, and callable instances, including inherited `__call__` implementations.
  - [x] Detect yielding resources reached through statically resolvable nested providers, including annotated and keyword-only dependencies; leave unknown decorators and cycles unresolved.
  - [x] Apply yielding-stream and async-field checks to `Middleware` and its subclasses as dependency markers.
  - [x] Report direct stream-returning actions with a yielding dependency declared in the action decorator, including middleware.
  - [x] Keep this diagnostic for directly constructed services when static inference cannot resolve a configured action decorator; do not guess overridden attribute access or unknown decorators.
  - [x] Report directly invoked, nested calls to an imported `functools.partial` when an omitted yielding dependency is statically known; respect supplied arguments and leave mutable saved partials and unknown unpacking unresolved.
  - [x] Recognize filled Python 3.14 `Placeholder` arguments in direct and nested partial calls with literal bound values and positional calls. Leave invalid, dynamically bound, keyword and variadic cases unresolved.
  - [x] Recognize statically assigned dependency markers and aliases in direct stream calls, without guessing reassigned or cyclic names.
  - [x] Leave decorated generator providers unresolved when their decorators may change the result, while recognizing static generator methods.
  - [x] Leave generator sources unresolved when an unknown decorator may turn them into another type.
  - [x] Report calls on freshly constructed services with a statically identifiable yielding dependency field, while leaving customized construction and unknown receivers unresolved.
  - [x] Apply the same check when a service method is saved in a local variable before it is called.
  - [x] Report direct calls through the receiver of a `typing.final` service when a yielding field cannot be replaced by a typed subclass. Leave extensible services and reassigned receivers unresolved.
  - [x] Verify that an action returning an existing async generator without a yielding dependency preserves the exact generator object.
  - [x] Keep a service field's yielding dependency open through a REST coroutine-returned iterator, close it normally on success, and forward streaming and background failures.
  - [x] Preserve outer action arguments for service dependency fields when an async stream is returned and consumed after the outer action exits.
    The returned generator keeps its identity; concurrent same-module calls retain separate arguments and module boundaries remain isolated. The decorated callable is a function returning an async generator. A partially bound stream in a service does not hide the separately declared stream.
- [x] 5.3 Integrate middleware with adapters without bypassing or duplicating invocation boundaries; verify each boundary's execution count and DataS stream cleanup.
  Rechecked direct and REST invocation boundaries, nested request dependencies, DataS stream failures, and HTTP disconnects: 35 tests passed.
  - [x] Close active nested DataS streams before their parent on failure, early closure, and REST disconnect; preserve the original error, task ownership, and bounded tracking of streams without deferred work.
  - [x] Verify an ASGI middleware wraps a REST DataS stream once, with service and stream dependencies each closed once before middleware exits, on success and failure.
  - [x] Verify the same middleware and dependency cleanup boundaries when the REST client disconnects during a DataS stream.

## 6. Packaging, discovery, and standalone examples

- [x] 6.1 Update standalone A/B distributions, py.typed, dependencies, and extras; install real wheels and verify base A imports without local runtime dependencies and B[runtime] does not implicitly force A[runtime].
  Updated both example lockfiles for the REST and shared testing extras; verify locked sync and import boundaries for each module.
- [x] 6.2 Validate Python ranges, dependency versions, explicit local-source names/versions, and extra selection using standard package metadata/resolution; verify successful and conflicting installations with actionable diagnostics.
- [x] 6.2a Update the example lockfiles for the current local Modular dependency metadata and verify their import checks.
- [x] 6.2b Point package and site documentation links to fastsprout.dev and the primary source repository to GitLab; keep examples runnable from the published documentation.
- [x] 6.2c Keep README-based documentation generation aligned with the published logo and examples links.
- [x] 6.2d Regenerate the documentation home page after the source links move to GitLab.
- [x] 6.2e Package `TestRest` with the REST and shared testing extras, and verify lifespan state and cleanup with an ordinary FastAPI application.
  The current public name is `TestREST`.
  GitLab documentation checks and Pages install the REST extra for the API reference and REST examples.
- [ ] 6.3 Update standard entry-point discovery for the accepted API and explicit provider selection; verify discovery has no activation side effects and a selected remote provider blocks local implementation imports.
  - [x] Verify discovery orders installed module dependencies without configuring modules or opening their resources. Remote provider selection remains deferred.
    Fresh FastSprout and A/B wheels passed the discovery check outside the checkout on Python 3.12, 3.13 and 3.14; settings construction and configuration were set to fail if called.
- [x] 6.3a Reconcile runtime-extra activation with standard installed metadata, which does not record which root extras were selected. Keep the requirement that a consumer declares its provider's base package, and resolve or revise the existing expected-failure case without assuming an extra was installed.
  A provider declared as a base dependency is activated and configured; an extra-only dependency is rejected. Extras explicitly requested by another package remain discoverable, but a root package's selected extras cannot be inferred from installed metadata.
- [x] 6.4 Migrate module_service_a/module_service_b to the accepted API. On Python 3.12–3.14, fresh environments installed FastSprout and B from local wheels, resolved A as B's dependency, and passed all 26 example tests per version with no source checkout on the import path. The tests cover the B -> A quote, concurrent invocation cleanup, and closed facade rejection.
- [x] 6.5 Review examples for readable default structure and real implementations; verify there are no mandatory ModuleInfo/describe operations, empty layers, .py.example files, shared external startup scripts, or deployment-mode branches.

## 7. Application adapters and process separation before 1.0.0 — deferred

- [x] Group related implementation and test files by responsibility. Move Core dependency-stream helpers, Common source-analysis helpers and REST exception-documentation helpers into cohesive packages; update imports and preserve behavior. Review other repeated filename prefixes before moving them, and verify import boundaries, runtime tests, typing, and coverage.
  Common action classification now resides with method inspection, keeping the declaration module within the 300-line limit without a new package or changed public bindings.
- [x] 7.0a Group existing Common action-type inspection with method inspection while preserving declaration behavior.
- [x] 7.0b Export shared binding and class-method helpers from their owning Common module.
- [x] 7.0c Group Common binding tests by behavior within the module-size limit.
- [x] 7.0d Keep Boot selection and Modular receiver tests compatible with import and test-phase lint rules.
- [x] 7.0e Separate REST exception-handler examples from their documentation tests within the module-size limit.
  The moved packages pass Ruff, Pylint, BasedPyright and all 14 import-linter contracts. The later full non-integration run passed 4,581 tests with 100% statement coverage; two known cases remained expected failures.

- [x] 7.1 Implement lightweight interface declarations for native function actions and groups, including @action classes, Service, and DataS; verify stacking, group defaults, member refinements, bound signatures, help, direct-call typing, and inspection without concrete transport SDK imports.
- [x] 7.1a Preserve module settings, explicit action dependencies, inherited class binding, and operation metadata when an interface group exposes an async class method decorated with `@action`.
- [x] 7.1b Read shared wrapped action metadata once while preserving repeated explicit declarations, including repeated use of the same binding object.
- [x] 7.1b1 Count each explicit Common declaration once across the source and bound callable, even when the callable was captured before a later declaration. Preserve two declarations of the same binding object.
- [x] 7.1b2 Reject the same REST binding explicitly declared twice and accept GET/Query when a bound action retains an older copy of the metadata.
- [x] 7.1c Prepare inherited async methods and generators in interface groups with module settings and Python receiver binding, without wrapping existing action-group streams twice.
- [x] 7.1c1 Preserve module settings for synchronous group methods and generators called with their receiver as a keyword argument.
- [x] 7.1c1a Run declared group and class-action dependencies for methods whose receiver has any valid Python name, without applying those dependencies to standalone functions.
- [x] 7.1c1a1 Preserve resolved annotations on already supplied arguments in dependency binding results.
- [x] 7.1c1a2 Propagate errors raised by annotation metadata on supplied arguments.
- [x] 7.1c1b Preserve Python receiver binding for a synchronous generator assigned from another class.
- [x] 7.1c1c Preserve cached synchronous methods and their module dependencies when declaring the whole group or decorating the method explicitly.
- [x] 7.1c1d Preserve module settings for individually declared synchronous methods and generators with any receiver name, including cached methods and keyword receivers.
- [x] 7.1c2 Support Python 3.14 action-group annotations that reference a type declared later in the module. Avoid evaluating annotation expressions more than once, and reconcile error timing with the existing declaration contract.
  Catch invalid declarations with the project's static checks before execution; do not require a separate runtime validation step for errors those checks can detect.
  Also preserve methods with a quoted local receiver type: an already supplied receiver currently fails injection when its local class name is unavailable to `get_type_hints`.
  Resolvable annotations on supplied arguments remain visible in the binding result; skip unresolved supplied types without evaluating other annotations twice or removing their resolved types.
  Distinguish an unavailable type from an exception raised by annotation code; do not suppress user-code errors.
- [x] 7.1c2a Resolve a quoted local receiver type from the supplied receiver for native and REST action-group calls, preserving module settings, resolved annotations and one evaluation of annotation metadata.
- [x] 7.1c2b Skip an unavailable simple type name in an already supplied function argument's string annotation, when the function uses its native signature, without repeating other annotation metadata; retain errors from unsupplied types and metadata.
- [x] 7.1c2c Apply the same rule to explicitly supplied callable signatures, retaining their annotations and error behavior.
- [x] 7.1c2d Resolve annotations in declaration order when a supplied type may be unavailable, including types introduced by earlier metadata and errors raised by those types.
- [x] 7.1c2e Preserve an unavailable, supplied module-less `ForwardRef` in native and explicit signatures while resolving explicitly module-owned references normally.
- [x] 7.1c2f Resolve group annotations in order when a later simple type name is unavailable at declaration, without repeating earlier metadata; preserve metadata errors and validate a type introduced by earlier metadata.
- [x] 7.1c2g Apply ordered group annotation resolution when the only unavailable type is inside a generic or union, preserving `no_type_check`, metadata errors, and types introduced by earlier metadata.
- [x] 7.1c2h Apply ordered group annotation resolution to explicitly supplied method signatures, preserving metadata errors, custom annotations on `no_type_check` functions, and REST invocation once the type is available.
- [x] 7.1c2i Resolve conditional type annotations in group signatures without repeating earlier metadata, and preserve condition errors when the missing condition name is distinct from unavailable type names.
- [x] 7.1c2j Preserve a missing condition name when it also appears as an unavailable type in a conditional annotation, without rejecting a type reference reached after a short-circuited condition.
  The earlier declaration-time checks in 7.1c2f–j are superseded by static diagnostics and deferred annotation resolution when the interface needs the signature.
- [x] 7.1c2k Preserve genuinely deferred Python 3.14 annotations on positional `@action` functions and methods until invocation, including a result type declared later and metadata evaluated once.
- [x] 7.1c2l Preserve genuinely deferred result annotations on zero-argument `@action` functions without evaluating their metadata before invocation.
- [x] 7.1c2m Check inherited public service methods statically, including Python overrides, before removing eager runtime annotation validation.
- [x] 7.1c2m1 Allow the Pylint implementation to import the standard library, Astroid and Pylint while retaining the import restriction for application code.
- [x] 7.1c2m2 Group interface decorator resolution separately from the checker so both remain within the module size limit and pass their own lint rules.
- [x] 7.1c2m3 Verify mypy and Pyright report invalid decorated service action inputs, results and multiple payloads, while accepting injected dependencies.
- [x] 7.1c2m4 Report missing result annotations on service actions in the linter, including inherited methods.
- [x] Keep undecorated inherited methods only in explicit compatibility-test fixtures while retaining the linter rule for application code.
- [x] 7.1c2m5 Remove separate REST group annotation validation at declaration and route registration; resolve annotations when mounting routes.
- [x] 7.1c2m5a Verify errors from user-defined generic annotations retain their cause when mounting REST routes.
- [x] Align Python 3.14 async group tests with deferred annotation resolution: declaration does not evaluate annotations, and inspecting the signature preserves the Python error without repeating metadata.
- [x] 7.1c2m6 Resolve explicit-signature metadata once per action invocation without caching it across independent calls.
- [x] 7.1c2m7 Remove annotation analysis that was used only by the removed declaration-time validator.
- [x] Type the builtins namespace as a mapping so Python 3.14 type checking accepts module namespaces without changing runtime behavior.
- [x] 7.1c2m8 Defer Python 3.14 annotations for actions with only keyword or variadic parameters.
- [x] 7.1c3 Preserve Python receiver binding and typing for an individually decorated `@action` method whose receiver is not named `self`, without rebinding separately declared action fields or breaking static methods in either decorator order.
- [x] 7.1c3a Bind an individually decorated method at runtime without rebinding separately declared action fields or static methods.
- [x] 7.1c3b Bind an action assigned after class creation when the class is later prepared as an action group.
- [x] 7.1c3c Preserve receiver binding for an explicit FunctionAction assigned after class creation.
- [x] 7.1c3d Type-check a single-schema action method with any receiver name in mypy and Pyright, including REST declarations, without changing standalone action typing.
- [x] 7.1c4 Preserve the receiver of assigned synchronous group methods and generators when Python 3.14 prepares deferred annotations, including receivers not named `self`. Verify direct invocation and REST with module settings.
- [x] 7.1c5 Handle async group methods whose deferred annotations resolve a name to the method itself, including methods assigned from another class. Reconcile this with Python's class-scope name resolution without repeating annotation side effects.
  Python 3.14 class-scope name resolution remains authoritative: an invalid annotation raises the same error as ordinary Python instead of changing its scope.
- [x] 7.1d Resolve explicitly provided dependencies added by decorators around async stream actions, including inherited group methods, while retaining forwarding order, the public signature and distinct interface bindings.
- [x] 7.1e Preserve explicit repeated interface bindings when a wrapped action gains declarations after its wrapper is created.
- [x] 7.1f Preserve an action's existing interface bindings when a `__wrapped__` link is assigned after the action was declared, without duplicating metadata on prepared class methods.
- [x] 7.1g Accept `@action` around a static method, preserving action dependencies, module settings, type checking and interface bindings in either decorator order.
- [x] 7.1g1 Keep the static-method example title and navigation in sync with generated documentation.
- [x] 7.1g2 Share the section layout between the example index and sidebar, so generated REST examples appear under Interfaces / REST in both.
- [x] 7.1h Describe bound actions in Common without a transport dependency, including typed inputs, group operation defaults and action overrides, hierarchy, stream items and framework errors for invalid signatures.
- [x] 7.1i Inspect actions wrapping callable instances and partial callable streams, preserving their typed signatures through Boot.
- [x] 7.1i1 Preserve dependencies and interface bindings on standalone sync and async generators.
  Group preparation handles static generators separately from member generators.
- [x] 7.1i2 Prepare generator actions and static and class methods in Common, preserving their Python receiver behavior and existing declarations.
- [x] 7.1j Declare REST methods, query and WebSocket metadata on native actions and groups without importing an HTTP server; retain typed status names.
- [x] 7.1j1 Verify REST declarations remain usable when the optional FastAPI dependency is unavailable.
- [x] 7.1k Lint interface decorator order and incompatible REST method stacks while allowing the GET/query pair.
- [x] 7.1k1 Follow unambiguous assigned decorator aliases in the interface-order and REST-stack linter without treating shadowed names as framework decorators.
- [x] 7.1l Expose an existing action through a static facade field and REST without a forwarding function.
- [x] 7.1l1 Bind externally defined class methods and static streams exposed through facade fields without allowing business methods in the facade.
- [x] 7.2 Implement the FastAPI REST adapter's automatic registration for explicitly included modules and public group/subset/use-case declarations; verify real requests call the same native actions with their existing schemas, DI, and middleware and require no hand-written forwarding endpoints.
  - [x] Build documentation strictly after the service dependency override fix. Verify all 48 REST example pages contain their full Python source and filenames without raw repository source URLs, and that Boot, Modular and REST API pages are present.
  - [x] Recheck the non-integration suite after the service dependency override fix: 5,500 tests passed with 100% statement coverage; 47 were skipped and 65 integration or Docker tests deselected. All 48 REST examples passed against the installed wheel with FastAPI 0.141.0 and 0.168.3 on Python 3.12.
  - [x] Recheck the non-integration suite after fixing module-owned route action dependencies: 5,494 tests passed with 100% statement coverage; 47 were skipped and 65 integration or Docker tests deselected.
  - [x] Verify selected service actions, facade-free namespaces, installed module dependencies, and native action middleware over real REST requests. The focused registration suite passed 30 tests.
  - [x] Recheck the installed wheel after the structural facade fixes: all 47 REST examples passed outside the checkout on Python 3.12-3.14 with FastAPI 0.141.0 and 0.168.3. On each combination, two Gunicorn workers served a request and OpenAPI and shut down cleanly. The strict documentation build passed and all 47 REST example pages included their code and filename without raw repository source URLs. The non-integration suite passed 5,407 tests with 100% statement coverage; 47 were skipped and 65 deselected.
  - [x] Keep service and method dependencies together for HTTP and WebSocket actions, including when a method declares an empty or `None` dependency list. Verify the service's authorization cannot be skipped and runs before method dependencies.
  - [x] Resolve Core dependencies declared in REST service and method options with their module's settings and providers. Verify HTTP and WebSocket requests, native security, overrides, resource cleanup, caching and isolation across modules.
  - [x] Resolve module settings inside native security dependencies declared on REST routes, including later native overrides. Preserve OAuth scopes and OpenAPI, WebSocket authorization, and resource cleanup.
  - [x] Share a module-owned context between route authorization and its action for Core and native security dependencies, closing it once after the response.
  - [x] Bind service action methods used as REST route dependencies to their own instances and module settings; keep settings out of request parameters for both service and standalone actions.
  - [x] Honor class-visible overrides of service method dependencies in Python, HTTP and WebSocket; verify inherited and static actions, module settings and native override precedence.
  - [x] Recheck the non-integration suite after the stream identity and facade-property lint changes: 5,335 tests passed with 100% statement coverage in one run; 47 were skipped and 65 integration tests were deselected. On Python 3.12–3.14, all 47 REST examples, five stream regression tests, and a two-worker Gunicorn request, OpenAPI check, and shutdown passed against the installed wheel outside the checkout.
  - [x] Recheck the installed-wheel Common and REST suites on Python 3.12–3.14 with FastAPI 0.141.0 and 0.168.3. FastAPI 0.141.0 passed 1,363 runtime tests on Python 3.12 and 3.13 and 1,376 on 3.14; 39, 39 and 26 were skipped. FastAPI 0.168.3 passed 1,388 runtime tests on Python 3.12 and 3.13 and 1,401 on 3.14; 14, 14 and one were skipped. The 14 typing tests passed separately in every configuration with mypy and Pyright.
  - [x] Build the current documentation with strict validation and check all 47 generated REST example pages contain their Python code and filenames without raw repository source URLs.
  - [x] Register an integer path converter before an overlapping float converter on an otherwise matching path, including when the float route is hidden from OpenAPI.
  - [x] Register a typed path converter before an unconstrained string converter with the same parameter count, so a hidden generic route cannot shadow the typed route.
  - [x] Report an unassigned facade field with a directly named function-local service annotation through Pylint when postponed evaluation would silently omit the field; leave explicit instances and unrelated typing-only fields alone.
  - [x] Retain service field values and yielding dependencies through streamed and ordinary REST responses and their background tasks, including failures and disconnects, while isolating concurrent requests and closing eager nested actions on return.
  - [x] Keep service field values accessible to background tasks scheduled by streaming actions, including concurrent request-dependent fields and resource cleanup.
  - [x] Expire inherited service field values when their resource scope closes, while retaining them for tasks using an active response or nested stream.
  - [x] Verify and demonstrate selecting individual service methods for REST while keeping other actions callable only in Python, including module settings and OpenAPI.
  - [x] Verify an installed module's REST action calls a dependency through its facade without exposing the dependency's routes until it is selected.
  - [x] Preserve kebab-case query aliases and their validation metadata with both the minimum and current supported FastAPI releases.
  - [x] Preserve an explicitly empty query alias or validation alias as FastAPI does, including HTTP and WebSocket validation and OpenAPI.
  - [x] Preserve native header underscore conversion and explicit aliases in requests, validation errors, and OpenAPI.
    A schema with an explicit header alias matches FastAPI for valid requests, missing headers, and OpenAPI on the supported FastAPI bounds.
  - [x] Apply kebab-case to default field names inside a `Query()` schema. Preserve explicit aliases, schema validation and the original schema type, and keep body/JSON behavior unchanged. Verify requests, errors and OpenAPI without requiring `Field(alias=...)`.
    Accept the schema's existing input alias as well as the kebab-case name; document the kebab-case name in OpenAPI. Preserve the schema's existing input names for before validators.
  - [x] Show the default query schema naming in a runnable example and explain accepted input names in the REST guide.
  - [x] Use default query naming in the nested routing example without repeating the alias.
  - [x] Explain path validation through FastSprout fields without requiring a facade or importing FastAPI in application code.
  - [x] Document `fastsprout.core.Depends` for REST and align the request-check explanation with its service declaration.
  - [x] Use FastSprout response and exception types in the REST guide.
  - [x] Export the native SSE response from REST and demonstrate a typed event stream without importing FastAPI.
  - [x] Expose SSE event metadata through a typed FastSprout schema.
  - [x] Keep the SSE data field's JSON Schema consistent with native FastAPI while avoiding `Any` in the public annotation.
  - [x] Provide a typed streaming response for raw chunks without importing FastAPI.
  - [x] Record the public streaming types in the module execution specification.
  - [x] Recheck streaming changes: the full non-integration suite passed 4,672 tests with 100% statement coverage; 47 tests were skipped and the slotted-group case remains an expected failure. The installed wheel ran all 27 REST examples on Python 3.12–3.14; the streaming examples also ran against the minimum and current supported FastAPI versions. The strict documentation build passed.
  - [x] Recheck the DataS join typing change with the full non-integration suite: 4,674 tests passed with 100% statement coverage; 47 were skipped and the slotted-group case remains an expected failure.
  - [x] Declare the REST guide's query schema as query input so its GET action does not require a request body.
  - [x] Link every generated REST example to self-contained setup instructions. All 19 examples ran outside the checkout with the installed REST wheel, `httpx`, and the documented project version; the strict MkDocs build passed.
  - [x] Correct the standalone request example's installation command to include its testing imports. Verified the installed wheel and Gunicorn outside the checkout.
  - [x] Recheck all 46 runnable REST examples with the installed wheel and the documented `[rest,testing-data]` extras outside the checkout. All passed on Python 3.12, 3.13, and 3.14.
  - [x] Include both module source files needed by the multiple-modules REST example in the published setup guide, so it runs without a repository checkout.
  - [x] Show the filename above each published REST example so its module routes match the example output.
  - [x] Document errors from request-aware service field dependencies in OpenAPI.
    Preserve static analysis through partial subclasses and partials wrapped by decorators without invoking user-defined attribute access.
  - [x] Document the data testing extra required by the CRUD examples so their SQLite test setup works from an installed wheel.
    All 38 REST examples ran from the installed wheel outside the checkout on Python 3.12, 3.13, and 3.14. The REST test suite also passed 1,127 tests with 13 skips on FastAPI 0.168.0.
  - [x] Verify Common and REST against the installed wheel outside the checkout on Python 3.13 and 3.14: 1,260 tests passed with 14 skips on 3.13, and 1,273 passed with one skip on 3.14.
  - [x] Recheck the non-integration suite and local quality checks: 4,885 tests passed with 100% statement coverage, 47 skips and one expected failure. Full Pylint passed with 10/10, import contracts and Ruff passed, and public type completeness reached 100%. Two installed-wheel Gunicorn workers served a REST request and OpenAPI and shut down cleanly.
  - **`feat/rest` review goal.** Before review, verify REST and Common on all supported Python versions, run the non-integration CI checks with the required coverage, exercise installed-wheel examples, and verify Gunicorn startup and shutdown. Resolve known lifecycle failures before claiming the branch is ready.
  - [x] Recheck the non-integration suite after the ownership lint changes: 4,661 passed with 100% coverage on the unchanged production code. The run had two expected failures; a subsequent test change resolved the runtime-extra case and confirmed the remaining slotted-group expected failure. The built wheel reports indirect ownership ambiguity outside the checkout.
  - [x] Keep REST actions available when optional source inspection encounters a tokenization error in a changed source file.
  - [x] Verify file-backed action source when its filename differs from the module origin; changed source does not supply statuses for the running action.
  - [x] Apply the same source verification to subclasses of Python's source-file loader.
  - [x] Verify file-backed actions loaded through Python's `SourceLoader` interface, including custom implementations.
  - [x] Cover an untyped DataS update rejection in process and a supplied constructor parameter with a conditional unavailable type. Combined coverage from the full non-integration run and the changed lint/test cases is 100%.
  - Broader FastAPI parity and remote GitLab artifact verification remain follow-ups. Keep verification runs off `development`, `main` and release tags.

  - [x] Recheck the branch after the supplied-annotation fixes. The non-integration suite passed 4,521 tests with 100% statement coverage; 42 tests were skipped and two known cases remain expected failures. Ruff, Pylint, Pyright and the strict documentation build passed. All 25 REST examples and two-worker Gunicorn startup and shutdown passed with the installed wheel on Python 3.12–3.14. Common, REST and Core dependency tests also passed on installed Python 3.13 and 3.14 wheels.

  - [x] First FastAPI increment. Modular selects public actions, Boot passes the bound actions to REST, and `interfaces.common` provides declarations and signatures. Verify typed HTTP input and startup with the runnable modular example.
    A runnable REST example includes two modules in one interface and shows each action using its own module settings.
  - [x] Mount REST routes and FastAPI-generated documentation at `/api/{module}/v{major}` using the owning module name and package version. Document the behavior and verify multiple majors in one Boot run.
  - [x] Read the installed distribution version for a facade-free namespace, including editable installs without a package index; ignore unrelated distributions and reject ambiguous ownership.
  - [x] Install Boot and Modular through the REST extra. Use Gunicorn's ASGI worker and FastAPI lifespan to activate and close modules in the worker.
  - [x] Use the shared testing extra with REST instead of a separate testing-rest extra. The installed `[rest,testing]` wheel runs the REST testing example on Python 3.12 and 3.14; `testing` includes HTTPX.
  - [x] Preserve configured OpenAPI servers and root-path insertion for versioned APIs without modifying the parent application's server list.
  - [x] Preserve the parent router's default response class, additional response metadata, and operation ID generation in versioned APIs.
  - [x] Preserve router redirect and content-type behavior, OpenAPI visibility, tags, deprecation, callbacks, and webhooks in versioned APIs.
  - [x] Apply a custom FastAPI route class to versioned HTTP actions.
  - [x] Preserve FastAPI debug mode for unhandled errors in versioned actions.
  - [x] Share FastAPI application state with versioned HTTP and WebSocket actions.
  - [x] Preserve the FastAPI router's current default handler for unmatched HTTP and WebSocket requests under versioned prefixes, including replacement during startup or later.
  - [x] Recheck the installed-wheel matrix on Python 3.12–3.14 after removing automatic PATCH, including the minimum and current supported FastAPI versions.
    After removal, a freshly built wheel was installed outside the checkout with `[rest,testing,data-sql]`. Common, REST and Testing Interfaces tests passed with FastAPI 0.141.0: 926 on Python 3.12 and 3.13, 930 on 3.14; 30, 30 and 26 skipped respectively. With FastAPI 0.168.0, 951 passed on 3.12 and 3.13 and 955 on 3.14; five, five and one skipped respectively. Eight typing tests were deselected in each run.
    Before automatic PATCH was removed, fresh Python 3.12–3.14 installations of the wheel with `[rest,testing,data-sql]` resolved FastAPI 0.168.0 and Starlette 1.10.0. Outside the checkout, the REST and Testing Interfaces suites passed 1,177 tests with five skips on 3.12 and 3.13, and 1,181 with one skip on 3.14, including their typing checks. All 19 REST examples ran against the installed wheel on each version. Starlette warns that its `httpx` test client fallback is deprecated; it still works with the installed testing extra.
    The ten configurations reused preinstalled dependencies. Separate clean installations verified pip resolution for the REST and testing extras and served an independent REST module under Gunicorn's ASGI worker. A separate two-module wheel check verified version isolation and custom OpenAPI.
    Against the rebuilt wheel with FastAPI 0.141.1, mypy and BasedPyright passed the generator, status, and synchronous-action typing fixtures for each Python target (3.12–3.14). BasedPyright reported 100% type completeness for the REST public API on each target.
  - [x] Verify FastAPI function- and request-scoped dependencies, middleware, background tasks, and request-scoped stream cleanup.
  - [x] Verify multipart requests with multiple uploaded files and form values, including file cleanup after the response.
    Generated routes also infer multipart from aliased `Path | None` and `list[Path]` annotations without `File()`. Verified successful uploads, missing-file validation and multipart OpenAPI against native FastAPI.
  - [x] Decode an optional unmarked `BaseSchema` containing upload fields as multipart. An absent body uses the declared default, supplied fields produce the schema, and OpenAPI, validation, file cleanup, and explicit FastAPI markers remain correct.
    Verified required and optional bodies, aliased unions, direct calls, explicit defaults and markers, and mixed unions on Python 3.12 with FastAPI 0.141.1 and Python 3.13–3.14 with FastAPI 0.168.3. The example runs from an installed wheel without a repository checkout.
  - [x] Preserve merged `Annotated` field metadata and validators when inferring multipart for required and optional upload schemas.
  - [x] Preserve application and router body limits and verify them and multipart form limits against native FastAPI when those settings are supported.
    FastAPI 0.166 comparisons also cover changing application and router limits during startup, after route registration.
  - [x] Type and forward FastAPI per-route `max_body_size` and `form_limits` when supported; reject unsupported options with a framework error on older versions. Verify route and application limit precedence against native FastAPI.
  - [x] Verify native OAuth2 security scopes reach dependencies, enforce authorization, and appear in versioned OpenAPI.
    Explicit callable signatures are respected by Common and Core, including wrapped functions and partials, so replacing an annotation with a FastAPI security dependency cannot be bypassed by the wrapped annotation.
    On Python 3.14.10 and FastAPI 0.166.0, 21 focused signature tests passed outside the checkout against a freshly built and installed FastSprout wheel.
    Request fields must also match their FastAPI validation rules. The same callable and header name do not make a weaker constraint, a different type, or a new default equivalent.
  - [x] Verify native dependency caching, `use_cache=False`, and isolation between requests.
  - [x] Keep action dependencies open through FastAPI background tasks and response completion, including generator actions.
    Concurrent direct generators keep their resources separate. A decorated generator driven by the response worker also keeps its dependencies open when its invocation adds work to the injected FastAPI `BackgroundTasks`. Its worker owns cleanup and receives background failures and cancellation, including suppression. Nested calls that add background work keep their resources through the response and close before their parent. A nested call without work closes during iteration, even if its parent later adds a task. Verified ASGI 2.3 and 2.4, independent sequential invocations, and disconnect cleanup.
    A streaming action also retains its dependencies when it schedules work through a FastAPI dependency rather than declaring `BackgroundTasks` itself. The scheduled job sees the resource open and failures reach its cleanup.
    Plain responses match native FastAPI for directly attached and injected background work. An explicitly attached task takes precedence over injected tasks, the action dependency stays open until it finishes, and the same background failure reaches dependency cleanup without changing the already-sent response.
    A dependency declared on a REST route can also invoke an action and schedule work using that action's resource. The HTTP request scope starts before application and route dependencies so neither closes its action resource before the response's background work.
  - [x] Verify and preserve the same action-resource lifetime when background work is scheduled by an application-level dependency, including streaming responses.
    Both successful and failing background jobs see the resource open through ordinary and generator responses. Failures reach cleanup after the already-sent response, and WebSocket actions do not enter the HTTP resource scope.
  - [x] Preserve FastAPI dependency overrides when the application replaces its override mapping, for HTTP and WebSocket actions.
  - [x] Recheck changed dependency signatures when any FastAPI override triggers dependency graph rebuilding.
    Explicit interface decorators on enabled `DataS` operations survive the CRUD invocation guard. Disabled operations are not registered. Verified REST dispatch and static response documentation for an overridden create operation.
    A decorated subclass overrides its supplied options in Python MRO order and retains the parent options it omits. Verified inherited access dependency, status, and tags with a subclass summary override.
  - [x] Use FastAPI `Path` aliases in generated and explicit paths, for normal REST actions.
    Generic aliases of models and collections, including nullable aliases, are request bodies; scalar aliases remain path candidates. Explicit FastAPI markers retain precedence.
    Explicit query sequences preserve repeated values and validation when their type is a generic alias, including nullable aliases.
    Generic aliases for uploads retain implicit and explicit multipart handling, including optional files and aliases nested in repeated files.
  - [x] Apply a custom FastAPI OpenAPI URL to versioned schemas and documentation pages.
  - [x] Keep PATCH explicit; do not generate PATCH from GET or PUT.
  - [x] Report missing HTTP or WebSocket routes after REST registration as framework errors, including when the route list is empty or already contains other routes.
  - [x] Generate REST CRUD routes from enabled DataS operations and configured schemas through `@rest` on DataS subclasses. A configured PATCH schema calls `DataS.patch` directly.
  - [x] Skip CRUD schema validation when no CRUD routes are enabled, while keeping custom actions available.
  - [x] Check that Pylint accepts inherited DataS actions and requires a decorator on each newly declared public action.
  - [x] Make generated item PUT replace any supplied writable fields and preserve omitted fields without extra configuration; retain validation, OpenAPI and custom update behavior.
  - [x] Expose enabled bulk create, update, patch and delete through REST CRUD at `/bulk`; validate reserved-path conflicts and cover requests, responses, dependencies and OpenAPI.
    - [x] Generate bulk creation with `POST /bulk`, configured chunk size, request validation, route conflict checks, and a runnable example.
    - [x] Generate `DELETE /bulk` for a list of IDs and return the deleted count.
    - [x] Generate `PUT /bulk` for partial field updates on existing records.
    - [x] Generate `PATCH /bulk` using the configured patch schema.
    - [x] Generate `POST /bulk/upsert`.
    - [x] Report statically identifiable conflicts with generated bulk routes in Pylint, respecting disabled operations and explicit overrides.
    - [x] Verify runtime rejection of a dynamically supplied conflicting route without triggering the static conflict rule in the test itself.
    - [x] Enable the reserved-route rule in projects generated by Boot and verify their Pylint configuration.
    - [x] Enable the reserved-route rule in this repository and document its plugin for existing projects.
  - [x] Allow a DataS subclass to declare chunk size, dependencies, and enabled operations through typed `DataS.options(...)`; preserve inherited configuration and explicit constructor overrides.
  - [x] Validate chunk size as a positive integer when configuring or constructing a DataS service.
  - [x] Reject unknown DataS operation names when configuring or constructing a service.
  - [x] Reject invalid dependency markers when configuring or constructing a DataS service.
  - [x] Configure typed joins through DataS options and preserve entity compatibility, inheritance, and REST CRUD responses.
  - [x] Reject joins missing Joinable members when configuring or constructing a DataS service, while allowing structural implementations.
  - [x] Report invalid join names, fields, and targets as FastSprout errors when preparing REST CRUD routes instead of leaking Python attribute or type errors.
  - [x] Expose basic DataS CRUD operations through `@rest` on a DataS subclass, including configured operations and REST group options; verify HTTP, OpenAPI, typing, and the runnable CRUD example.
  - [x] Verify `@rest` CRUD uses joins configured on the DataS subclass and returns the projected related entity.
  - [x] Configure a typed pagination model in DataS options; preserve inheritance and constructor overrides, check model compatibility in mypy and Pyright, and show its REST output in a runnable example.
  - [x] Reject pagination models that are not Page subclasses when configuring or constructing a service.
  - [x] Include generated actions when naming custom actions in a service, so a single custom query does not collide with CRUD; retain the single-action path when all generated operations are disabled.
  - [x] Extend DataS options to cover schemas and pagination without moving DataS configuration into Common or REST.
    - [x] Configure a read DTO on a DataS subclass with an explicit read type; preserve constructor overrides, check mypy and Pyright, and expose its REST response.
    - [x] Configure the PATCH schema on a DataS subclass and type-check direct and bulk PATCH calls without repeating generic arguments; preserve existing annotations and constructor overrides.
    - [x] Configure the create schema on a DataS subclass, including alongside a PATCH schema; type-check direct and bulk create calls and expose both REST POST routes.
    - [x] Configure the update schema on a DataS subclass, including alongside create and PATCH schemas; type-check direct and bulk updates and expose both REST PUT routes.
    - [x] Document `DataS.options(update_schema=...)` without requiring a REST-specific declaration.
    - [x] Preserve module ownership and reserved bulk-route lint checks for DataS services with overloaded methods, including inherited services and overload aliases.
  - [x] Expose inherited DataS actions with `@rest` and update examples, lint rules, and static checks to use the service declaration. Verified REST registration, decorator lint rules, examples, and both type checkers.
    - [x] Show joined CRUD using a DataS subclass in the example and REST guide.
  - [ ] Expose DataS actions through each interface as it is implemented. Verify shared DataS settings, independent operation selection per interface, and explicit event-to-operation bindings.
    - [x] Generate enabled DataS operations once in Common for `@all_in`. Verify REST filtering, terminal and Web calls on shared data, MCP tools, compiled gRPC methods, and no implicit event subscriptions.
    - [x] Support `@all_in.datas()` on DataS subclasses with group selection, exclusions, explicit overrides, overlap diagnostics, typing tests and an example.
    - [x] Restrict `.datas(operations=...)` to DataS subclasses on REST, Web, gRPC, CLI, MCP and TUI. Remove positional entities and general decorator operation selection. Verify independent selections, type checks, Pylint and runtime validation.
    - [x] Select REST DataS operations with `@rest.datas(operations=...)` without changing native service operations; preserve custom actions, respect disabled operations, and validate the declaration.
    - [x] Report statically identifiable non-DataS REST selection targets in Pylint, including aliases and inherited classes; keep unknown targets unresolved.
  - [x] Cover valid and invalid DataS options and interface declarations in Pyright, mypy, and Pylint. Check option argument types with the DataS signature and declaration structure with Pylint.
    - [x] Report statically known invalid chunk sizes in `DataS.options(...)` and DataS constructors through Pylint, including aliases and inherited services; enable the rule in generated projects.
    - [x] Check chunk sizes on aliases of DataS.options and reject shared settings passed to interface selectors.
    - [x] Check chunk sizes declared on DataS service classes and inherited services, including invalid `None`.
    - [x] Report statically invalid DataS operation names and collection types in options, constructors, and service class declarations; enable the rule in generated projects.
    - [x] Report statically invalid DataS dependency collections and missing Depends markers in options, constructors, and service class declarations; enable the rule in generated projects.
    - [x] Report statically invalid DataS page models in options, constructors, and service class declarations; enable the rule in generated projects.
    - [x] Report statically invalid DataS read, create, update, and patch schemas in options, constructors, and service class declarations; enable the rule in generated projects.
    - [x] Report statically invalid DataS join collections and entries in options and service class declarations; enable the rule in generated projects.
  - [x] Ship the existing interface Pylint rules in the wheel and enable them in generated projects. Verify valid and invalid REST declarations through generated configuration and an installed wheel without requiring FastAPI for the plugin itself.
  - [x] Report repeated `@rest.datas` declarations on the same service through Pylint, including aliased decorators, without adding a runtime error.
  - [x] Verify nested HTTP and WebSocket service authorization stays active when an action declares empty or `None` dependencies.
  - [x] Reject DataS configuration on interface selectors and allow a subclass to narrow its inherited selection.
  - [x] Check configured `@rest.datas` aliases, including alias chains, for repeated declarations and unsupported selector arguments.
  - [x] Recheck interface lint changes: the full non-integration suite passed 4,682 tests with 100% statement coverage on Python 3.12; 47 were skipped and the slotted-group case remains an expected failure. Repository-wide Pylint and BasedPyright passed on Python 3.12–3.14; the latter reported nine warnings for deliberate non-`self` receivers in tests.
  - [x] Recheck inherited settings and configured alias lint changes: the full non-integration suite passed 4,684 tests with 100% statement coverage on Python 3.12; 47 were skipped and the slotted-group case remains an expected failure. The installed wheel reports both errors on Python 3.12–3.14.
  - [x] Verify custom CRUD methods on `DataS[Entity]` subclasses are typed by Pyright and mypy without plugins, assertions, or repeated default schema arguments; include `self.patch` with a custom patch schema.
  - [x] Add typed declarative joins to generated DataS CRUD reads with a single field-to-entity declaration and batched related loading.
  - [ ] Deferred: paired GET/PUT automatic PATCH. Unresolved validation cases are in [future-auto-patch.md](future-auto-patch.md).
  - [x] Compose FastAPI startup and shutdown handlers and router lifespans with Boot activation, including startup failure cleanup.
    FastAPI composes the lifespan contexts. Verified startup and shutdown without ASGI state, restart cleanup, and included router state on FastAPI 0.141.1 and 0.168.0.
  - [x] Verify API-key security against native FastAPI for header, cookie, and query keys with and without `auto_error`, including missing keys and OpenAPI security schemes.
  - [x] Verify HTTP Basic security against native FastAPI with and without `auto_error`, including missing, malformed, and valid credentials and OpenAPI security schemes.
  - [x] Export FastAPI security schemes, credentials, OAuth forms, and scopes through REST; verify native identity, typing, and a runnable HTTP Basic example on Python 3.12-3.14 with FastAPI 0.141.0 and 0.168.3.
  - [x] Export native body, cookie, file, and path markers through REST; verify their identity, validation, and a runnable cookies example on Python 3.12-3.14 with FastAPI 0.141.0 and 0.168.3.
  - [ ] Make an injected `ResponseSchema` match its annotation at runtime while preserving the shared native response identity, headers, cookies, status, and dependency behavior.
  - [ ] Provide WebSocket exception and disconnect handling through FastSprout while preserving native FastAPI behavior and the framework's exception contract.
    - [x] Export `WebSocketException` as a `FastSproutError` compatible with native FastAPI WebSocket handlers. Verify close codes, reasons and custom handlers before and after acceptance.
  - [x] Compare HTTP Digest and OpenID Connect with native FastAPI for missing, empty, mismatched and valid authorization, with and without `auto_error`; verify response headers and OpenAPI on FastAPI 0.141.1 and 0.168.3.
  - [x] Resolve a native FastAPI security dependency nested inside `fastsprout.core.Depends` without losing module-owned dependencies, request scope, overrides, or OpenAPI security metadata.
    - [x] Resolve security present at registration, including module settings, native request inputs, OAuth scopes, WebSockets, and streaming resource cleanup.
    - [x] Preserve Core and native override boundaries and Core caching, including `use_cache=False` before a cached dependency.
    - [x] Detect security introduced by a Core override after registration when the original provider has no native security. Verify nested overrides, request and WebSocket actions, Core and native override isolation, caching, and stream cleanup; startup overrides also appear in OpenAPI. As in FastAPI, overrides added after registration do not change OpenAPI.
  - [x] Resolve arbitrary module-owned Core dependencies nested inside a native FastAPI security provider while preserving native overrides and OpenAPI security metadata. Verified twelve nested providers with module settings and both Core and native overrides.
    - [x] Resolve direct module settings dependencies when a Core provider accepts `Request` or a path parameter, preserving native overrides and other native dependencies.
    - [x] Resolve direct module settings dependencies in a native `Security` provider while preserving security scopes, OpenAPI, and native overrides.
    - [x] Resolve direct Core dependencies registered or overridden by the module at startup in native security providers; honor later Core and FastAPI overrides for those dependencies.
    - [x] Resolve native security introduced or replaced by Core overrides inside native security providers, including later overrides, OAuth scopes, WebSockets, native override precedence, and startup OpenAPI metadata.
    - [x] Resolve module settings through nested Core functions and bound methods inside native security providers, retaining FastAPI security, dependency caching, and native overrides.
    - [x] Support callable objects and partial functions as nested Core dependencies inside native security providers, including native overrides.
    - [x] Resolve module settings through a native FastAPI dependency nested inside a security provider, preserving native overrides, per-request caching, and OpenAPI security metadata.
    - [x] Adapt native security functions and their native helpers when a later FastAPI override needs module settings; share the per-request cache when a helper also appears directly on the action.
    - [x] Apply native overrides of HTTP Basic and OAuth2 security schemes with module settings while retaining authorization scopes and OpenAPI security definitions.
    - [x] Resolve `Context(...)` inside native security providers and providers nested under Core `Depends`, sharing invocation context with the action and cleaning up resources.
    - [x] Keep Core generator dependencies in native security cached and open through streaming responses; close them on both security rejection and successful completion.
    - [x] Accept FastSprout `Context()` and `Depends()` defaults in Ruff for generated projects without disabling checks for other function-call defaults.
  - [x] Compare native function- and request-scoped dependencies around a streamed response. Both close in the same order as FastAPI.
  - [x] Compare native function- and request-scoped dependency cleanup around a streaming response with a background task.
  - [x] Preserve FastAPI's dependency error propagation when that background task fails.
  - [x] Compare reading a validated request body from shared service dependencies with native FastAPI, including request identity and cached body reuse.
  - [ ] Follow-up outside the review goal: compare remaining native FastAPI request, response, validation, forms, uploads, security, background tasks, and dependency behavior without duplicating actions.
    - [x] Compare form schema aliases, repeated values, validation errors and OpenAPI with native FastAPI. The installed wheel passed on Python 3.12–3.14 with FastAPI 0.141.0 and 0.168.3.
    - [x] Resolve native OAuth2 forms nested in Core dependencies with module settings and document the form body in OpenAPI.
    - [x] Add runnable REST examples and generated documentation for request markers and the public API key, OAuth2, OpenID Connect, and HTTP Digest security helpers.
    - [x] Show `fastsprout.core.Path` for uploads, DataF chunk reads, optional documents, aliases, and attachment downloads.
    - [x] Show explicit `@rest.put` and `@rest.delete` actions in a runnable example.
    - [x] Distinguish demo OAuth2 tokens from identity-provider validation in examples and generated docs.
    - [x] Explain the purpose of REST and its relationship to Actions, Modular, Boot, and Common in the REST guide.
    - [x] Verify legacy builtins and unresolved REST annotations on Python 3.12-3.14, including coverage on 3.14.
    An action and its native dependency receive the same response object. Status, headers, and cookies set by either match FastAPI.
    Cookie schemas preserve explicit aliases, validation, accepted input names and OpenAPI parameters compared with native FastAPI.
    PEP 695 aliases for FastAPI `Header`, `Query`, and `Path` retain their parameter locations in generated routes and OpenAPI. An aliased `Request` is injected and does not become a path parameter.
    Nested and specialized generic aliases of FastAPI parameter declarations retain their locations, aliases, and constraints in generated routes and OpenAPI.
    A nested `Request` alias is injected, and FastAPI owns a dependency declared through a specialized generic alias. Its override still applies, and the next public argument becomes the path key.
    PEP 695 aliases of a Pydantic model or list remain request bodies on generated routes, including after an injected request parameter. Valid requests, 422 responses, and the request-body OpenAPI entry are verified.
    PEP 695 aliases preserve whether a dependency belongs to FastSprout or FastAPI. A native FastAPI override affects only the native dependency, even if both use the same provider callable.
    A specialized generic FastSprout dependency is resolved by Core in direct module calls and generated routes, never exposed as client input. Implicit Core dependencies use the alias's concrete type.
    Dependency overrides mutated or replaced through the HTTP request or WebSocket application affect subsequent requests as in FastAPI.
    A native and a versioned HTTP route using the same request-scoped dependency share FastAPI's native concurrency limit. Cancelling a waiting native request does not consume a slot or prevent the next request from acquiring it.
    Uploaded files remain open during streamed responses and their background tasks, and close after both successful and failing background tasks, matching native FastAPI. On an ASGI client disconnect, files close and native yield dependencies receive the disconnect before cleanup.
  - [ ] Follow-up outside the review goal: compare remaining native FastAPI app and router configuration for versioned APIs, including lifespan, middleware, exception handlers, dependencies, and OpenAPI customizations.
    An APIRouter with FastAPI's native frontend registration can be included in an API version. Comparisons verify that a generated action wins over a static file at the same path, and that frontend dependencies, HEAD, HTML navigation fallback, and missing asset responses follow the installed FastAPI version.
    A router included directly in a version during parent startup now runs its own lifespan. Its state is visible in that version and does not replace state on the parent. Version cleanup runs before parent cleanup, and a failed version startup removes the mounted routes. A root router added after `REST.asgi()` also starts before the versions and closes after them, whether added to the app or its router.
    A configured FastAPI router prefix is included in generated HTTP and WebSocket paths within the version mount. If that prefix already declares the inferred action key, it appears only once. Compared both forms with native FastAPI, including OpenAPI path parameters.
    An ASGI factory receives the REST-compatible FastAPI constructor without a duplicate option list. Constructor lifespan state reaches versioned actions, native and versioned OpenAPI caches remain independent, and FastAPI 0.166 telemetry runs under the root configuration without reappearing in a version when disabled.
    Versioned apps use FastAPI's native lifespan dependency solver when present. Its request state stays local to the mounted version, and its resources close before the module shuts down. Versioned SSE tests verify startup, reuse across requests, and cleanup, including under a custom server that runs the supplied ASGI lifespan.
    The version's dependency cache is installed only for the mounted request. Ordinary `request.state` remains shared with parent HTTP middleware in both directions, as for a native route. Keys supplied by a version's lifespan can shadow root keys without changing what parent middleware sees before or after `call_next`. Writes and deletions of those keys stay inside the version request.
    The same provider registered on the native app and two versions opens three independent resources. Repeated requests reuse only their own resource, shutdown closes them in reverse startup order, and a second lifespan on the same ASGI app starts with fresh resources.
    A version's WebSocket and HTTP endpoints share their own lifespan dependency across connections. Normal WebSocket closure does not release it before application shutdown, and a restart opens a new resource.
    Form limits changed by startup handlers produce the same 400 response as native FastAPI for versioned routes.
    Constructor body limits and per-action overrides match native FastAPI for streamed request bodies without a Content-Length, including an override of zero. Multipart route overrides can raise the inherited field limit without removing an independent file limit.
    Replacing the FastAPI application's state remains visible to HTTP and WebSocket actions, unless the version explicitly overrides it.
    The same applies to replacement or removal of legacy application `extra` when that attribute is present.
    OpenAPI metadata and the OpenAPI specification version set during startup are inherited by versioned schemas, while explicit version metadata remains independent.
    Regenerating a versioned OpenAPI schema after serving requests reads current parent metadata for both default and custom OpenAPI callbacks. As with native FastAPI, existing cached schemas stay unchanged until invalidated, and explicit version metadata remains independent.
    Versioned Swagger UI reads the current application title, UI parameters and OAuth initialization even after serving a request. Explicit version settings, including disabled UI parameters, override the parent. The rendered page matches native FastAPI apart from the version prefix.
    Swagger UI and ReDoc also read the current OpenAPI URL, and Swagger UI reads the current OAuth redirect URL. Explicit version overrides are retained and registered routes are unchanged, as in native FastAPI.
    Custom OpenAPI callbacks read version-local Swagger UI parameters and OAuth initialization. Assigning either setting during the callback affects only the selected version.
    Changes to FastAPI's `root_path_in_servers` during startup and after the first schema request match native FastAPI. An explicit setting on a versioned app leaves the parent unchanged.
    A custom OpenAPI callback also sees the selected version's `root_path_in_servers`, including a version-specific override. The parent still sees its own setting outside the callback.
    The versioned schema reads the parent server list configured during startup, unless the version assigned or changed its own list. Later parent changes appear when the FastAPI OpenAPI cache is regenerated.
    In-place edits to a server entry in a version no longer leak to the parent or disappear when the parent replaces its server list. Verified version-local edits against native FastAPI during startup.
    Contact, license, tag and external-documentation metadata use the same isolation as servers. A custom OpenAPI callback can edit a version's contact in place without changing the parent.
    Replacing the webhook router during startup is reflected in default and custom OpenAPI schemas, while explicit version webhook routers remain independent.
    Adding a webhook to a version's router, including in its OpenAPI callback, leaves the parent and sibling version route lists unchanged. Versions without local webhook changes inherit later parent registrations when their schema is regenerated.
    Replacing an empty parent webhook router with another empty router also updates the registration options inherited by untouched versions. Tests verify a new prefix at startup and after startup.
    Removing default HTTP or request-validation handlers before serving preserves the same fallback response as FastAPI, including removal during startup. A missing HTTP or WebSocket route delegated to the root router's fallback exposes the root application, root lifespan state, and the original ASGI root path, including proxy prefixes and nested mounts. A fallback registered directly on a version keeps the version's scope.
    Exceptions raised by a delegated root fallback reach the root HTTP, WebSocket, or server-error handler even if the version has its own handlers and HTTP middleware. A version-local fallback keeps its own error policy.
    The delegated fallback and root error handler share the same ASGI request scope. Request metadata and endpoint changes made by the fallback reach the root handler just as they do on a native route miss.
    Version middleware that catches exceptions cannot replace an unsent root fallback response. A version-local fallback can still use that middleware, and a response the root fallback already started survives a later background error.
    When the mounted version inherits the same server-error policy, parent user middleware intercepts exceptions before the server handler, and an unhandled exception invokes that handler only once. An independently configured version retains its own server-error middleware. After an exception exits the version, parent middleware and the server-error handler see the root in `request.app`, as for native routes. A version-local handler sees its own FastAPI application. The root middleware also retains its app while a mounted stream is still running. Once response headers are sent, the middleware sees the selected route, endpoint, path parameters and updates to shared request state. The stream retains its versioned application.
    Root CORS and GZip middleware match native FastAPI for preflight, compressed success, handled HTTP errors, and responses from the root server-error handler.
    Behind a proxy, parent middleware and server-error handlers retain the parent application's ASGI root path. The versioned action still sees its full mount path.
    Parent `app.openapi` overrides can use the current application's router, routes, version, servers, metadata, OpenAPI version, and schema cache for each version independently. References captured before the callback retain their original objects; verify remaining custom OpenAPI patterns and application configuration.
    Custom OpenAPI callbacks also see version-local documentation URLs. A schema URL write inside the callback no longer changes the parent, and versions without an override still see the current parent URL. The version's `app.state` and `app.extra` are also visible through the callback. Applications inherit those objects until replaced, and assignments or deletion inside a version callback affect only that version.
    Removing a Swagger UI or OAuth override from a version-specific OpenAPI callback restores inheritance without deleting the parent application's configuration.
    Editing inherited Swagger or nested OAuth settings in place inside a version-specific OpenAPI callback keeps the edits in that version. A read-only callback still observes later parent settings on the version's docs page.
    Explicit `tags=None` and `responses=None` match FastAPI defaults, including generated OpenAPI.
    Explicit response classes are selected by identity even when their metaclass makes them falsey; runtime content and default-status documentation retain the selected class.
    Default response status inspection bypasses custom metaclass attribute lookup while retaining static and class method initializers.
    Explicit tags, summary, description, response descriptions, additional responses, deprecation, operation ID and OpenAPI extensions also match a native FastAPI route; route naming and reverse URL lookup work during the application lifespan.
    A positional-only HTTP input works with a keyword-only FastSprout dependency. A positional-only dependency before an exposed positional-only input fails at startup instead of shifting arguments at request time.
    Native FastAPI route-configuration errors carry the HTTP method or WebSocket path in a FastSprout startup error. Exceptions raised by custom route classes and operation ID callbacks retain their original type and identity, even when they use a class also raised by FastAPI. Pydantic validation of native route options still produces a FastSprout startup error; validation initiated by a custom route reports its original error.
    Explicit CONNECT actions dispatch like FastAPI's native CONNECT routes, including status codes and OpenAPI visibility. They obey the same decorator-stack rules as other methods and do not implement a proxy tunnel.
    A generated `:path` catch-all is registered after ordinary paths regardless of parameter count, matching native FastAPI when the catch-all is added last.
    HTTP and WebSocket routes can read raw path parameters from a native connection injected into the action or its dependencies. REST still rejects undeclared placeholders if the route has no connection input.
    Reverse links between root routes and versioned actions match native FastAPI under a named, parameterized mount. Verified both direct requests and a proxy root path without rewriting host, scheme, or mount parameters.
    Inferred response statuses reuse the descriptions of mixed-case wildcard and default responses accepted by FastAPI (for example `4xx` and `DEFAULT`), at the route and router levels. Invalid response models for these keys still fail native registration.
  - [x] Preserve native response serialization controls for action return annotations, including aliases and include/exclude behavior, without requiring a separately declared response model. Verified all six controls against native FastAPI responses.
  - [x] Support and test per-action WebSocket names and dependencies alongside HTTP route configuration, including inherited and overridden service dependencies.
  - [ ] Follow-up outside the review goal: track additional version-specific FastAPI differences as individual tasks with executable comparisons.
    An earlier local experiment combined coverage artifacts across Python versions and tested FastAPI 0.166.0 on Python 3.14. The combined GitLab gate was removed; it is not the current CI configuration.
    The same wheel started two Gunicorn ASGI workers over a Unix socket, served versioned HTTP and OpenAPI with a root router added after `REST.asgi()`, and shut both workers down cleanly. The locked local repository run had 4,086 passed, 41 skipped, 59 deselected and four expected failures. The 100% repository coverage gate failed at 99.72%; the combined evidence across both FastAPI versions reached 99.98% and does not replace the per-run gate. Two subsequent focused regressions verify that a closed stream does not close its resource again or suppress a response error, and that binding a class-method action directly to a subclass instance retains the subclass. Both passed on the locked and upper-end configurations, bringing combined repository statement coverage to 11,705/11,705.
    Constructor signature checks now cover FastAPI and APIRouter as well as native HTTP and WebSocket registration. The checks detect newly exposed options that still need a decision on root ownership or inheritance by a version. Behavioral tests are still required for parity.
    Full-repository BasedPyright passes. The runtime fixtures still test typed Pydantic extras, recursive and forward references, and cyclic aliases. No diagnostics were suppressed.
    A stable single-process Python 3.13 local suite passed 3,777 tests with 30 skipped, 59 deselected and eight expected failures. Docker, external integrations and slow tests were excluded. Repository coverage was 99.71%, below the 100% checker threshold.
    A separately built and installed module wheel (version 2.3.0) exposed `/api/v2/ping` through an installed FastSprout wheel on Python 3.14.10/FastAPI 0.166.0; successful and failing HTTP calls and the generated 418 OpenAPI response passed outside both source trees.
    Slash redirects configured on the parent propagate to versioned routes during startup and after the first request; a native FastAPI comparison covers live changes. Debug mode configured during startup or before the first custom-server request also propagates. Distinct settings on a versioned app are retained.
    Explicit version debug and slash redirect settings are retained even when equal to the initially inherited value. Versions without a slash redirect override follow the parent at request time.
    A later Python 3.13 regression run covered the local non-integration, non-Docker, non-slow tests by layer and file. Two mypy 2.3.1 internal errors in Core and Actions passed when rerun separately; it was not a single-process or overall coverage run.
    On Python 3.13/FastAPI 0.141.1, the repository's non-integration, non-Docker, non-slow tests were run in separate batches: 3,466 passed, 17 skipped, and 10 expected failures. Collection selected 3,493 tests and deselected 59; the batches overlap on two Testing Interfaces tests. This is not a single-process run, an overall coverage measurement, or an external-service check.
  - [x] Stream iterator results as native FastAPI JSON Lines. Verify OpenAPI item schemas and cleanup on exhaustion and disconnect.
    An annotated generic stream alias preserves item constraints in OpenAPI and returns the same native response-validation error for an invalid item.
  - [x] Verify native SSE events retain their data, type, ID, and retry interval.
    The native SSE comparison verifies typed `Last-Event-ID`, event ordering, response headers, and request-dependency cleanup after background work.
  - [x] Preserve the arguments of a standalone async generator exposed as a facade field. On Python 3.14 and FastAPI 0.166.0, SSE responses use the integer lifespan dependency through Boot and an external ASGI lifespan, including an inherited facade field.
  - [x] Close synchronous iterators exposing `close()` after streaming, disconnect, or AnyIO cancellation, including non-generator iterators.
  - [x] Keep dependencies and async body generators open for directly returned streaming responses, including disconnect and AnyIO cancellation cleanup.
    Returning the same streaming response with a reiterable async body keeps it usable for later and concurrent requests, including when the body defines `aclose()`. Each request owns its cleanup even if iteration never starts, and direct iteration outside FastSprout still uses the original body.
    Returned async iterable bodies close their iterators on disconnect, including task-bound resources and a separately closeable iterable. Closeable iterators remain available through background tasks, including failures. Direct async generators with active AnyIO cancel scopes close in their iteration task on disconnect and cancellation under ASGI 2.3 and 2.4; native context propagation remains intact.
    A generator's own deadline also releases its scope under ASGI 2.3 and 2.4; on 2.4 Starlette reports its `TimeoutError` as `ClientDisconnect` because `TimeoutError` is an `OSError`.
    A custom streaming response can leave its generator partially consumed for background work, as in native FastAPI. The ASGI 2.4 test also keeps a task-bound cancellation scope open until that work completes.
    The fresh FastSprout wheel passed 36 copied streaming tests outside the checkout on Python 3.14.10/FastAPI 0.166.0, including the custom response and deadline cases.
    A fresh FastSprout wheel passed 22 selected streaming tests outside the checkout on Python 3.14.10/FastAPI 0.166.0, with one expected failure for custom-iterator context propagation.
    A standalone FastAPI 0.166.0 probe also leaves the generator open on both ASGI versions and reports task-bound cleanup errors, so native behavior is not a sufficient cleanup oracle for this case.
  - [x] Preserve native FastAPI context propagation from a returned async iterable to its background task. ASGI 2.4 iterates in the request task; older ASGI versions retain the isolated worker. Tests cover closeable iterators, concurrent requests, disconnect, cancellation and failing background tasks.
    A fresh FastSprout wheel passed all 32 copied streaming response, context and cancellation tests outside the checkout on Python 3.14.10/FastAPI 0.166.0.
  - [x] Preserve byte-range requests and action dependency lifetime for directly returned FastAPI file responses.
  - [x] Support async generator methods on facades and action groups, preserving direct-call typing, module ownership, dependencies, and stream cleanup.
  - [x] Expose inherited sync, async, and async-generator methods on REST services without modifying their parent classes.
  - [x] Expose static sync and async service and facade methods, including inherited methods and either REST decorator order.
  - [x] Support REST-declared class methods on facades and services, preserving class binding, module ownership, inherited methods, both decorator orders, and sync, async, and generator lifetimes.
    Async, synchronous, async-generator, and synchronous-generator class methods preserve subclass binding, module settings, and lifecycle in both decorator orders. Async class methods also retain action dependencies. Class streams preserve FastAPI dependencies, request validation, OpenAPI, background task lifetime, and disconnect cleanup. Two concurrently active module versions using the same inherited group resolve their own settings even while their JSON Lines streams overlap. Re-exporting another module's bound class action is rejected.
    Inherited synchronous methods and synchronous and asynchronous generator methods retain their direct-call types through both decorator orders. mypy and BasedPyright verified positive and negative typing cases against an installed wheel for Python 3.12–3.14. BasedPyright reported 100% type completeness for the REST package, independent of runtime parity.
  - [x] Support static async-generator methods and synchronous generator methods with module ownership and cleanup.
    Synchronous and async static generators work on facades and services, including both decorator orders, module settings, disconnect and shutdown. Separate modules using the same group class retain their own settings during concurrent HTTP requests and direct calls. Re-exporting a bound static generator from another module is rejected. A suspended static sync generator receives direct `send` calls and runs its finalizer at module shutdown. HTTP disconnect tests for both static generator types show the generator closes before its dependency.
  - [x] Resolve dependencies for directly called standalone async generator functions while preserving their types.
  - [x] Support synchronous standalone, facade, and group actions without blocking the event loop, preserving native FastAPI and FastSprout dependencies and direct-call behavior.
    Synchronous methods wrapped with `functools.lru_cache` stay cached and run in the worker thread, whether exposed explicitly or by a REST service declaration.
    Synchronous facade and group methods, including inherited methods, and standalone facade actions preserve request-bound and asynchronous dependencies, background cleanup, module ownership, and typed facade protocols. A separate HTTP request completes while a standalone action waits in a worker; that action receives both a native dependency override and a FastSprout async dependency. Direct sync calls reject async dependencies with a framework error, as specified.
  - [x] Support standalone and group generator functions, including synchronous generators, with their direct-call types and invocation lifetimes preserved.
    The REST guide describes generator ownership through facades and action groups and does not suggest declaring business methods on facades.
    Synchronous facade generators with asynchronous yield dependencies are exposed and tested for disconnect and module shutdown.
    A group can expose a standalone synchronous generator without an additional decorator or a synthetic receiver argument. The same callable works through the facade and as a native JSON Lines route.
    Concurrent HTTP calls to two modules using the same group read their own settings. Module shutdown closes suspended standalone group generators. Assigning an already-bound async generator to another facade or group preserves its original ownership, so activation rejects the re-export even if the destination action is inferred without a field annotation.
  - [x] Expose explicitly written native WebSocket actions with their dependencies and cleanup; do not generate WebSockets from HTTP generators.
    Custom WebSocket exception handlers registered before startup and yield-dependency cleanup match native FastAPI before and after acceptance. HTTP denial responses from both WebSocket actions and dependencies retain their status, body, and headers. HTTP and WebSocket exception handlers registered during startup now follow the native middleware's build timing, including when TestClient builds middleware before startup.
    A fresh FastSprout wheel passed 79 copied collision, validation, handler, and startup tests outside the checkout on Python 3.14.10/FastAPI 0.166.0; the test module supplied its own project version.
  - [x] Verify native WebSocket subprotocol negotiation, binary messages, and close codes through a versioned action.
  - [x] Apply native FastAPI exception handlers at runtime and include statically resolvable statuses in OpenAPI. Document unhandled 500 responses without exposing internal errors.
    `REST.exception_handler` accepts synchronous and asynchronous handlers with their original types. Synchronous handlers run in a worker thread; statically known statuses remain visible in OpenAPI.
    A fixed-status HTTP exception keeps its documented status when a subclass inherits the constructor unchanged, for both `raise Error` and `raise Error()`. Inference is skipped if the subclass changes where the constructor's `super()` resolves.
    For a simple forwarding constructor, static analysis binds explicit positional and keyword arguments and reads omitted values from the loaded defaults. It does not evaluate default expressions, expanded arguments, or conditional status transformations in the constructor.
    A native exception handler can translate a status with a literal mapping's `get` and preserve the original status as its fallback. OpenAPI reflects the actual response without running the handler or assuming the outcome of an arbitrary call in the fallback.
    OpenAPI includes statically known statuses from a custom `RequestValidationError` handler on routes with validated request inputs, including inputs declared only by dependencies. Routes without inputs do not advertise that status, and FastAPI's standard 422 documentation is preserved. When the default validation handler is removed, an invalid request uses the configured server-error handler and its statically known status also appears in OpenAPI. Native runtime comparison covers removal before and during startup.
    For a route with native response validation, OpenAPI includes statically known statuses from a custom `ResponseValidationError` handler, including handlers registered at startup. The generated endpoint returns the same handler payload and status as native FastAPI.
    Server error handlers registered for `500` or `Exception` use FastAPI's registration order; detected statuses follow debug mode and more specific exception handlers.
    OpenAPI also documents the status when a handler assigns a built-in response to a local variable and immediately returns it. A response mutated between assignment and return is not assumed to keep the original status. The same applies to a statically mapped status and to the result of awaiting FastAPI’s native HTTP exception handler.
    Positional status inference stops at unknown argument expansions, including nested expansions; a status established before the expansion remains documented.
    A built-in response's default status is inferred through literal positional and keyword expansions when neither can override it. Unknown nested keyword spreads still suppress default-status inference.
    A handler that directly awaits and returns FastAPI's native HTTP exception handler with its original arguments preserves the inferred status, whether it forwards them positionally or by keyword. A handler that mutates or replaces the exception is not treated as transparent.
    Conditional direct forwarding retains both the original FastAPI status on the delegated branch and the explicit status of a fallback response.
    A sync or async handler that directly copies the exception status into a built-in response also preserves that status in OpenAPI. The inference does not apply when the handler changes the exception, or when a nested call or assignment could change it before the response is constructed.
    A direct response with a conditional status can document both a forwarded exception status and a fixed fallback when either branch can be taken. If an equality check compares the incoming HTTP status to a statically resolved HTTP status, OpenAPI only includes the reachable result for that exception. A 503 translated to 429 does not advertise an unreachable 410 or 502.
    A conditional choice between two response objects also documents the copied exception status and the fixed fallback. A function call inside the condition still suppresses the copied status when it could mutate the exception.
    A handler that translates the incoming status using a literal mapping with integer keys or named FastAPI and standard-library HTTP status keys documents only the selected mapped status. The final duplicate key wins as in Python, and unknown keys suppress inference. Verified the HTTP response and versioned OpenAPI without calling the handler during inference.
  - [x] Skip unreachable errors in statically empty collections, including nested unpacking; leave dynamic and invalid unpacking unresolved.
    Common control-flow analysis also excludes responses and errors after a terminating `try/finally`, while retaining paths reachable through conditional returns or exception handlers.
    Conditional `finally` branches that all replace the original exception exclude its status; a possible bare re-raise preserves it.
    Literal `if` branches and falsy literal loop bodies, including negated constants, do not add unreachable responses; reachable loop `else` branches remain visible.
    Empty literal `for` loops also exclude their unreachable bodies while retaining their `else` branches; dynamic and nonempty iterables remain conservative.
    Empty literal collections used as conditions, including nested `not` expressions and `while` loops, also exclude unreachable exceptions without evaluating application code.
    Callable discovery, safe static name resolution, exception-type matching, and reachable return-call analysis are shared in Common, while REST interprets HTTP-specific errors; action and handler analysis uses the original definition even when the callable is renamed.
    The Common source analyzer has 100% statement coverage in the targeted exception-documentation tests (87 passed on Python 3.13); this is not a full-suite coverage result.
    An earlier Interfaces and Testing Interfaces run on Python 3.13 covered all 2,144 statements then present: 811 passed, 24 skipped, 13 expected failures, 6 typing cases deselected. This is historical evidence, not the current coverage result or full integration.
    Those three typing cases subsequently passed with BasedPyright and separately with mypy using its cache disabled; the mypy checks used the same fixtures' diagnostic verification outside pytest.
  - [x] Preserve Python's handler ordering when documenting an HTTP error that is re-raised by one handler and could match a later handler; remain conservative for unresolved handlers.
  - [x] Ship statically derived public action and exception documentation in the module wheel. Verify Docs and OpenAPI can consume it without a checkout or executing actions, and cache source analysis for local development.
    Descriptions and exception lookups for the same installed module share one cached document and one code fingerprint. A change to either the metadata or the module invalidates the cached result. All 13 bytecode-documentation tests passed outside the checkout against an installed framework wheel.
    Installed a framework wheel and a separate bytecode-only module wheel under Python 3.14/FastAPI 0.166.0 with `-OO`. OpenAPI recovered the stripped action description and HTTP 418 metadata outside both checkouts. An explicit route description still wins. Both packaged fallbacks reject stale fingerprints.
    Verified the fingerprint against two separately installed wheels on Python 3.14/FastAPI 0.166.0. The installed framework loaded the bytecode-only module through its entry points and served the HTTP and OpenAPI 418 without the module source.
    REST rejects exception metadata when the packaged bytecode does not match the code used to generate it. Recompiling an action with a different status no longer documents the old one.
    If the bytecode and metadata are replaced while a process still serves the old loaded action, OpenAPI does not attach the new build's metadata until the matching action is loaded.
    Metadata generated before optimization works with bytecode built at any of Python's three optimization levels. The regressions compile with `-O` and `-OO` after generating metadata, restore the stripped description and inferred response, and reject rewritten bytecode. All 16 packaged-documentation tests passed from an installed framework wheel outside the checkout.
    A `functools.partial` action documents its underlying function, including after optimization strips its docstring, unless the partial supplies its own description. Bound arguments remain bound and do not become HTTP inputs.
    A separate MkDocs build rendered a public action description and its declared HTTP 404 from an installed bytecode-only inventory wheel. The extraction ran in a clean environment without FastAPI or any application import, using the installed distribution metadata. It describes the action's static exceptions; the application's OpenAPI remains the source for statuses after custom handlers run.
    Regenerating metadata from a bytecode-only module fails explicitly before writing. Installed metadata is left intact and remains readable.
    For bytecode-only imports, exception analysis uses verified packaged metadata even when the compiler's recorded source path still points to a different source revision. Shared source discovery does not analyze that file for the installed callable.
    For standard source imports, exception analysis also declines to infer statuses from an edited source file until that code is loaded. It checks and analyzes the same cached source snapshot without executing the source, including edits that preserve the file size and modification time.
    An action may assign an exception to a local immediately before raising it. Source analysis and the packaged document preserve the inferred status without evaluating the action or assuming a status after possible mutation. The same holds for `raise error from None`; a dynamic cause that could change the error remains unresolved.
    Oversized nesting in optional JSON metadata no longer blocks application startup. Invalid exception entries are ignored without discarding valid entries or affecting request handling. In-memory modules and source files that become invalid after loading are also treated as lacking packaged documentation.
    A normal installed module wheel with Python source documents action exceptions without a checkout. The optional REST metadata writer packages statically analyzed exception cases next to the corresponding module. Bytecode-only modules consume the cases without source and use the application's native exception handlers to map statuses. The HTTP regression checks both the generated status and a handler override. A separate installed bytecode-only wheel registered through module entry points served both the HTTP 404 and the documented 404 at its installed major version. Verify broader public action documentation before closing this task.
- [ ] 7.3 Define serializable context fields and reconstruction for request/response and events; verify runtime resources/caches stay local and no unsupported context values cross the boundary.
- [ ] 7.4 Define public schema/event/enum/error/service compatibility and deployed-provider checks; verify incompatible contracts fail explicitly and local pip versions are not treated as proof of remote compatibility.
- [ ] 7.5 Run the same complete installed module artifact in a monolith and two real processes before 1.0.0; verify B -> A business results, public errors, cancellation, context propagation, and compatibility using configuration changes only.
- [x] 7.6 Implement the ready MCP adapter with automatic tool registration and shared runtime ownership, including HTTP operation and mounting with web; verify real tool calls reuse public actions without forwarding tools or a second module activation.
- [x] 7.7 Implement the ready Typer CLI adapter with automatic command registration; verify typed arguments, async invocation on the active runtime, the agreed exit-result contract, and cleanup without forwarding commands or nested event loops.
- [x] 7.8 Implement the ready TUI adapter's basic input forms and result views from action contracts; verify interactive invocation, input validation, group selection, and cleanup without mandatory hand-written forwarding forms.
- [x] 7.9 Implement the ready events adapter with automatic subscription registration using existing event capabilities; verify payload mapping to native actions, invocation context, outputs/errors, and cleanup without forwarding event handlers.

- [x] 7.10 Reuse CLI paths, completion, help and parsing in the default TUI prompt. Test complete commands, missing input, history and terminal ownership.
- [x] 7.11 Compose native function and method references with Textual widgets and reusable panels. Test DI, forms, tables, streams, cancellation and safe mounting.
- [x] 7.12 Infer default presentations from action contracts and support native Textual widgets in custom views.
- [x] 7.13 Generate a DataS view and individual CRUD controls. Test filters, sorting, pagination, selection, bulk changes, confirmation and disabled operations.
- [x] 7.14 Add optional Vim modes, navigation, search, help and typed key overrides. Use one Literal type for shortcut keys. Verify unannotated BINDINGS overrides with mypy and Pyright, and test footer keycaps, text entry, focus and destructive shortcuts with Textual Pilot.
- [x] 7.15 Publish runnable examples and generated docs for the prompt, composed actions, custom presentations, DataS and Vim bindings.

- [x] 7.16 Connect typed table selection to detail actions through Textual reactivity. Test empty selection, independent instances, stale reads and incompatible key types.
- [x] 7.17 Refresh linked views after successful mutations. Test preserved filters, sort order, selection and deletion of the selected record.
- [x] 7.18 Show loading, empty, validation and error states. Test read retry and prevent automatic write retries.
- [x] 7.19 Use the Textual screen stack for navigation. Verify focus and state restoration, mount and unmount cleanup and late results.
- [x] 7.20 Verify Textual themes, styles and custom widgets in a runnable split-view example.
- [x] 7.21 Resolve widget, screen and application bindings. Test conflicts, effective help and text input in Vim mode.
- [x] 7.22 Provide a reusable BaseTestTUI in Testing with Textual Pilot. Exercise default and custom screens, selection, saves, errors, navigation and cleanup.

- [x] 7.23 Start TUI from a View composing one or more facades. Verify typed references to public groups and actions in mypy and Pyright, module-owned instances and rejection of a standalone service root.
- [x] 7.24 Compose nested ActionGroups recursively. Reuse Common command paths and test collisions independently of the visual layout.
- [x] 7.25 Specialize ActionGroup for DataS. Bind list, detail and mutation components automatically within the same group instance. Test two modules using the same service class.
- [x] 7.26 Run one business service through CLI and TUI with identical schemas, validation and dependencies. Show the code a second interface reuses in a runnable example without duplicate forms, registrations or forwarding methods.
- [x] 7.27 Display images in TUI layouts and command history. Verify terminal fallback, accessible descriptions, streamed results and invalid input. Include a runnable example.
- [x] 7.28 Expose Boot.launch() as a synchronous console script and preserve CLI usage errors and async cleanup.
- [x] 7.29 Package a shared CLI and TUI application in one wheel with one command. Document uvx and uv tool install and verify both installed modes.
- [x] 7.30 Resolve interface groups before activation. Test Console with interactive input, CLI arguments, help, pipes and competing terminal owners.
- [x] 7.31 Implement Network for REST, MCP over HTTP, Web and gRPC. Share compatible ASGI routes and manage the native gRPC listener in the same group. Verify port and route conflicts, worker ownership and cleanup on failure.
- [x] 7.31a Give the example packages optional local Boot declarations. Run each wheel through CLI and TUI, verify that B loads A without starting A's Boot, and run the same modules under the monolith.
- [x] 7.31b Generate an optional package-local Boot with `fastsprout boot new --standalone`. Verify the installed command, action selection, import boundaries and the default passive package.
- [x] 7.31c Serve unary JSON calls with GRPC alone or alongside NiceGUI Web. Verify form submission, schema validation, shared settings, port conflicts and shutdown.
- [x] 7.31d Generate versioned Protobuf and typed Python clients from selected actions. Serve unary methods and generator responses with reflection, retain JSON routes and reject incompatible field or RPC changes with --check.
- [x] 7.31e Import proto3 messages and local imports into typed BaseSchema classes, retaining field numbers and wire types. Reject unsupported oneof declarations and existing outputs.
- [x] 7.31f Generate an installable REST server module from a local OpenAPI 3 JSON contract with typed requests, response schemas and explicit HTTP 501 stubs. Validate the contract before creating files.
- [x] 7.31g Select interfaces on services with `@all_in`, typed group literals and exclusions. Preserve explicit bindings and request models across interfaces in generated OpenAPI services.
- [x] 7.31h Generate service packages from local OpenAPI 3 JSON or proto3 RPC definitions. Reuse those services in new modules and verify unary and server-streaming RPCs with an original client.
- [x] 7.32 Implement Messaging for Events with broker connections owned by the group. Verify subscription startup, shared module activation with Network and shutdown of in-flight handlers.

## 8. Boot configuration and operations — deferred

- [ ] 8.1 Add module-owned environment configuration and named connection/session factories using existing primitives; document and test the single-connection default, explicit multi-connection lookup, invalid names, and startup validation without a Boot settings registry.
  - [x] Supply managed DataR dependencies automatically to actions, services, and DataS while preserving explicit provider overrides, rollback, and stream lifetimes.
  - [x] Verify and document module settings that opt in to a dotenv file, with environment and explicitly supplied settings taking precedence.
  - [x] Resolve SQL query and join sources through the same entity signpost contract as DataR, including concurrent contexts and source validation.
- [x] 8.2 Verify local readiness through `Hostable.active` and graceful shutdown through `Boot.run()`. Incomplete or failed startup never reaches adapters. On shutdown readiness ends before resource cleanup, and Boot waits for cleanup after adapter termination.
- [ ] 8.3 Add requested run/shell/task/migration CLI capabilities to their owning layer groups incrementally; verify each documented command against its actual capability rather than counting generator availability as completion.

## 9. Module generator, CLI, Git, and hooks — deferred

- [x] 9.1 Migrate the Boot Typer CLI and generator to the accepted module/facade API with the boot object and layer command groups; verify runtime imports do not load generation or CLI dependencies.
- [x] 9.1a Generate an annotation-only facade for the sample action without a forwarding constructor, and verify the generated module runs.
- [x] 9.1b Declare the generated settings class on the module and verify its action reads environment values on activation.
- [x] 9.2 Generate valid distribution/import names, destination, Python ranges, selected layers/structure, module dependencies, and ordinary/runtime-only requirements from metadata; test invalid names, incompatible versions, local-source validation, and existing-destination protection.
- [x] 9.2a Honor patch-level Python constraints in generated local and CI interpreter requests.
- [x] 9.2b Preserve exact prerelease, development, postrelease, and local Python version requests.
- [x] 9.3 Generate useful settings, facade exports, business capabilities, tests, import configuration, lockfile, and optional docs/assets; verify the output contains real implementations and the documented commands work.
- [x] 9.3a Use FastSprout's public imports in generated application code, tests, and docs; name generated entities with the `Entity` suffix.
- [x] 9.4 Initialize Git and install standard prek hooks by default, reusing an existing repository root with per-project configuration; verify a real invalid commit is rejected without manual prek install, with no nested .git or custom dispatcher, and explicit opt-out works.
- [x] 9.5 Generate from an installed wheel for multiple valid project names and selected layers; verify clean dependency resolution, lock, installation, execution, package builds, and project checks without parent environments or inaccessible paths.
- [ ] After a release containing Modular is published, generate a project with default package-index settings and verify installation and execution from that index. The published 0.2.0 package does not provide the `modular` extra.

## 10. Generated GitLab CI and GitHub Actions — deferred

- [x] 10.1 Update both generated workflows using metadata-compatible Python matrices and relevant lint/format/typing/import/test/package checks with reports and artifacts; validate their syntax and equivalent local commands.
- [x] 10.2 Avoid duplicate review pipelines and repeated full tests for verified development-to-main merges and tags, while keeping docs opt-in; verify the relevant event/ref combinations.
- [ ] 10.3 Verify actual generated projects in both remote CI providers when execution is authorized; record successful runs and rejection of a representative invalid change separately from local checks.
  - [x] Validate a generated GitLab workflow with GitLab's CI lint API. A valid configuration does not establish that its jobs ran successfully.

## 11. Optional inspection tooling — deferred

- [x] 11.1 Generate dependency graphs using shared import-linter/Grimp data and module declarations; verify consumer/provider direction, real internal structure, declared-versus-used edges, cycles, unresolved dependencies, export violations, and source locations.
  Installed A/B module wheels passed graph CLI checks on Python 3.12, 3.13 and 3.14 without documentation tools or module activation. The graph shows dependency direction and actual imports, detects cycles and identifiable facade violations with source lines, flags imports without a declared dependency, and fails clearly for a missing distribution. Unknown exports, dynamic access and ambiguous ownership remain unclassified.
  - [x] Flag direct named imports absent from another selected facade's plain `__all__` when source ownership is unambiguous; retain multiline import locations and leave unknown exports unclassified.
  - [x] Leave distribution import attribution unknown when its file records are unavailable; retain source-level imports and declared requirements.
  - [x] Report a missing required distribution through the graph CLI before module startup instead of generating an incomplete graph.
  - [x] Show cyclic declared module dependencies in the DOT graph without starting modules; retain Boot's startup rejection, including explicit self-dependencies.
  - [x] Include other Python source roots recorded in selected distributions when analyzing imports and facade boundaries; retain conservative treatment of shared or unavailable roots.
  - [x] Add static Grimp import edges between selected top-level source packages to the DOT graph, with line numbers and distinct styles for declared dependencies and observed imports. Mark bytecode-only packages as unavailable; missing dependencies and public-boundary violations remain open.
  - [x] Report whether the observed source imports contain a cycle without importing or activating the modules. The graph retains the import edges and their line numbers.
  - [x] Include one deterministic cycle path in import direction, including across independently launched CLI workers.
  - [x] Report every cyclic region and its participating modules, including overlapping cycles and independent regions, with one example path per region. Do not enumerate every possible path.
  - [x] Exclude self-references inferred from package member imports, so they do not appear as source cycles.
  - [x] Show non-standard external import roots and mark those unavailable in the inspection environment without importing them.
  - [x] Analyze absolute imports in selected standalone Python files without executing them, respecting Python source encodings and detecting cycles shared with packages. Leave bytecode-only and ZIP sources unresolved.
  - [x] Compare declared dependency edges with direct imports between distinct, available selected source roots. Leave shared or unavailable roots unlabelled, and do not claim that a dependency is unused when no static import is observed.
  - [x] Flag observed imports between selected distributions with no active direct module dependency, leaving shared or unavailable selected roots unclassified. Preserve source-level import locations and explain optional and typing-only imports.
  - [x] Flag possible imports across facade boundaries using selected distributions' file records and facade entry points. Leave shared, missing, or collapsed package ownership unchecked and document the static analysis limits.
- [x] 11.2 Choose a standard graph format/renderer and provide deterministic output independent of docs; verify repeatable generation without module activation, adapter execution, or secret reads, with optional CI/docs embedding.
  DOT output is independent of documentation dependencies and can be saved as a CI artifact. The optional Mermaid view is included in generated documentation. Runtime environment values and the project `.env` are not passed to inspection. Actual source-import analysis remains in 11.1.
  - [x] Render selected modules and their declared distribution dependencies as deterministic Graphviz DOT, with consumer-to-provider arrows, through `fastsprout boot graph`. Verify installed wheels work without documentation tools or module activation; this does not yet analyze source imports or calls.
  - [x] Preserve separate graph nodes for distinct inline facades that share the same qualified name.
- [x] 11.3 Migrate optional docs to the accepted public API with guides, assets, and full API coverage; verify hand-written guides survive regeneration and installation/runtime/default CI remain independent of docs tooling.
- [x] 11.4 Generate configuration.md and environment examples exclusively from settings definitions/defaults through pydantic-settings-export; verify a build with environment secrets does not reveal those values or activate modules.

## Workflow follow-up

- Review each explicitly selected increment and its exact staged checks before committing; commits, pushes, publication, and archival remain separate user instructions.
- Archive only when the tracked accepted scope is complete; do not describe historical prototypes or local-only checks as completed runtime/remote acceptance.

## 12. LLM-oriented code graphs — proposed for 0.4.0

- [ ] 12.1 Define a machine-readable graph contract for distribution dependencies, public facade symbols and typed relationships, with source locations and provenance. Evaluate JSON and standard graph formats before choosing one.
- [ ] 12.2 Generate the module and public-facade views using existing metadata and inspection facilities without activating modules, reading secrets or requiring documentation tools. Verify deterministic output and source navigation.
- [ ] 12.3 Investigate statically observed imports and calls, distinguish them from declared dependencies, and document unresolved dynamic calls and analysis limits. Decide the supported call-analysis scope before implementation.
- [ ] 12.4 Verify representative A/B modules, typed contracts and dependency-only packages, and document how an LLM and a developer use the output.

## 13. Unified startup, project settings and documentation — planned

- [x] 13.0 Discover interface-declared actions independently of a module's optional facade. Keep facade access restricted to explicitly exposed capabilities; preserve module settings, ownership, activation, dependency graphs, and interface selection without manually registering every action. Cover modules with and without a facade in runnable examples and tests.
  - [x] Verify a selected REST module can use an installed dependency without exposing that dependency's routes or registering the selected action in its facade.
  - [x] Diagnose statically ambiguous interface declarations in Pylint when multiple modules share their Python file, while respecting explicit facade exports.
  - [x] Type-check the Boot lint rules with mypy and Pyright while analyzing Astroid's installed source.
  - [x] Leave ambiguous interface declarations unregistered at runtime instead of raising an ownership error; report statically detectable cases through the linter.
  - [x] Diagnose ambiguous interface declarations shared by facade-free modules in the same Python file.
  - [x] Recognize the current namespace by its explicit Python import name as well as `__name__`.
  - [x] Diagnose a conflicting module inside a parent namespace package before startup.
  - [x] Recognize statically resolvable module protocol implementations when checking action ownership.
  - [x] Recognize module ownership when facade and namespace are passed by keyword.
  - [x] Guide users toward module-owned namespaces without requiring facade exports for private actions.
  - [x] Align the module execution specification with compile-time ownership diagnostics.
  - [x] Diagnose an unowned action file when its package initializer declares multiple facade modules, while respecting local owners, explicit exports and separate project boundaries.
  - [x] Follow re-exported local module declarations from separate files while excluding external and independently packaged facades.
  - [x] Follow local re-export chains through nested packages, stopping safely on cycles and project boundaries.
  - [x] Detect module ownership in unpacked assignments without treating a collection of modules as separate declarations.
  - [x] Track reassigned module names and aliases without reporting replaced declarations as active owners.
  - [x] Follow module instances referenced through local package attributes, while respecting project and facade boundaries.
  - [x] Detect owners declared in imported local submodules, including cyclic imports, without crossing project boundaries.
  - [x] Detect owners loaded through absolute submodule imports while ignoring missing imports and independent projects.
  - [x] Diagnose an unowned action imported alongside multiple modules in a startup file; preserve locally owned and explicitly exposed actions.
  - [x] Follow re-exported action imports through local aliases when checking the startup file; stop on cycles and external packages.
  - [x] Detect actions loaded through indirectly imported local modules; keep explicit ownership and facade exports valid.
  - [x] Extend the ownership linter to statically resolvable declarations spread across Python files.
  - [x] Resolve local, installed and editable versions for facade-free Python namespace packages, and reject namespaces owned by multiple projects or distributions.
  - [x] Discover actions and services declared in the facade's Python module with the same activation and settings, deduplicate facade exports, and avoid assigning unowned actions when several modules share that namespace.
  - [x] Detect an unowned interface action when two `Module` declarations share its Python file, including when only one is selected for startup, without a runtime ownership error.
  - [x] Ignore unrelated objects with dynamic attributes during discovery while recognizing module declarations that implement the protocol through properties.
  - [x] Ignore unrelated callable objects with dynamic attributes without invoking them while discovering actions.
  - [x] Discover already loaded actions in other Python files owned by the installed distribution, share module settings, and avoid assigning ambiguous actions without importing unrelated package files.
  - [x] Discover loaded actions from editable installations using pip's local project metadata and the existing module entry point, including re-exported facades; report malformed metadata as a framework error.
  - [x] Associate actions with the facade declared in the same Python file when another facade belongs to a different file, without publishing the other module's actions.
  - [x] Discover already loaded actions in a facade-free package's own submodules, keeping its settings and version while avoiding ambiguous assignments.
  - [x] Ignore external module objects imported into the package when their declaring namespace retains the same object; do not assign actions across competing local declarations.
  - [x] Recognize an external package's module declaration when its facade lives in a separate submodule.
- [x] 13.1 Allow a module to declare a settings class, constructed at activation, or an explicit instance. Verify required values, deferred construction, repeated activation, Boot interfaces, and settings injection into actions, Service and DataS.
- [x] 13.1a Include invalid field names and validation codes in settings errors without including environment values.
- [x] 13.1b Use module-owned settings declarations in the A/B example and verify both environment configuration and explicit test settings.
- [x] 13.1c Document activation-time settings and include the generated module directly in Boot examples.
- [x] 13.1d Verify both type checkers accept module settings classes through the Boot adapter protocol.
- [x] Type-check generic module activation for both settings classes and instances with mypy and Pyright.
- [x] Keep module settings tests compatible with the action type contract in mypy and Pyright while checking injected settings identity.
  The full non-integration suite passed with 100% coverage before this test-only adjustment; the updated settings tests and both type checkers pass separately.
- [x] Keep settings validation errors free of input-derived mapping keys and unexpected dotenv keys while retaining declared fields, aliases, and validation codes.
  Fresh installed wheels verified the redacted error and traceback on Python 3.12–3.14.
- [x] Report settings-source decoding failures as FastSprout errors while retaining `SettingsError` compatibility and omitting source error details.
  Installed wheels passed the malformed environment JSON check on Python 3.12–3.14.
- [x] 13.2 Add a Typer Boot command that selects the execution mode for modules declared in Python code, without listing modules on the command line. Define startup parameters with pydantic-settings. Verify dependency ordering, selecting B without exposing its dependency A, shared activation for multiple interfaces, diagnostics and coordinated shutdown.
  - [x] Preserve application changes to the import search path when the Boot CLI removes its temporary project path.
    Verified `fastsprout boot run` from an installed wheel on Python 3.12–3.14 when the application removes the temporary entry.
- [x] 13.3 Connect REST to Boot startup with a usable server configuration and no handwritten application entrypoint. Verify native FastAPI routes and lifespan remain available, server settings stay separate from module settings, and each worker opens and closes its own activation. Define a separate point for once-before-all-workers work.
  A fresh wheel passed the REST startup tests outside the checkout on Python 3.12, 3.13 and 3.14. Each run started two Gunicorn workers and checked module and FastAPI startup and cleanup, the once-only preparation callback, native and versioned routes, and module-owned settings.
- [x] 13.3a Start a directly declared Boot without a mode mapping, including REST worker startup; retain named mode mappings and report incompatible configuration. Update the runnable REST example and guide.
- [x] 13.4 Implement optional combined project `.env.example` and settings-reference generation using pydantic-settings-export, covering selected modules and their activated dependencies. Verify isolated defaults, required fields, package ownership, collision diagnostics and absence of runtime environment values or secrets.
  - [x] Check both settings output paths for incompatible files and symbolic links before replacing either output.
  - [x] Validate exporter metadata through precise structural contracts without casts, including when the installed exporter does not declare typing support.
- [x] 13.5 Generate optional project documentation from installed module public facades, services, actions, contracts, settings, dependencies and selected interface documentation. Generate service references by default with an opt-out, preserving typed signatures without inventing undocumented business rules.
  Installed A/B module and framework wheels passed CLI generation and strict MkDocs builds on Python 3.12, 3.13 and 3.14. The generated site includes facade and action signatures, public contracts, settings, dependency direction and the selected REST interface. Both service modes work without activating modules or exposing environment and dotenv values.
  - [x] Generate MkDocs references for public facade exports and namespace actions in selected modules and their dependencies, with service references enabled by default and an opt-out. Preserve typed signatures without requiring docstrings or module activation.
  - [x] Include importable service types declared on public facade fields or properties even when the facade's module does not separately export them; omit private fields and honor the service opt-out.
    Verified an installed module wheel with a decorated REST service: the strict static build renders its method and schema-typed signature without activating the module.
  - [x] Follow public nested service fields and typed properties from facade and namespace services, including inheritance and cycles. Document their schemas even with service references disabled; omit private fields and do not instantiate services.
  - [x] Document concrete schema arguments of generic services, including an inherited `DataS[Entity]`, without constructing the service and while respecting the service-reference opt-out.
  - [x] Include schemas configured by `DataS.options()` in generated module documentation without starting the service.
  - [x] Include schemas used by public facade and service fields and typed properties, including inherited fields, without evaluating properties or exposing private fields.
  - [x] Resolve public service annotations independently when an unrelated annotation is unavailable, including optional and generic types.
  - [x] Inspect quoted and ordinary Python 3.14 deferred facade/service annotations without evaluating their expressions; retain resolvable type references and tolerate unknown or recursive aliases.
  - [x] Document importable schemas used by facade service methods and their nested public schema fields without requiring separate exports; keep private schema fields out of discovery.
  - [x] Include schemas referenced by separately defined public facade actions, including nested schemas and with service references disabled; exclude private facade fields.
  - [x] Render typed signatures for importable public facade actions, including streams, without executing them or documenting private facade fields.
  - [x] Render source signatures for public facade actions defined inside functions, without evaluating runtime defaults; report unavailable source.
  - [x] Inspect wrapped facade actions without invoking custom `__wrapped__` attribute hooks when generating documentation.
  - [x] Document schemas used by standalone namespace actions and services without running them, including when service references are disabled.
  - [x] Keep explicit facade aliases for schemas used by namespace actions without repeating their internal definition paths; retain unexported referenced schemas.
  - [x] Preserve schemas of separately exported namespace services while omitting duplicate schema paths, including with service references disabled.
  - [x] Document unambiguously owned interface actions declared alongside a facade without requiring facade exports or executing the actions.
  - [x] Include enum types referenced by public service and namespace action contracts, including enums used by schema fields.
  - [x] Generate and link module settings documentation from settings definitions without reading the runtime environment or changing `.env.example`.
  - [x] List declared module dependencies in generated project documentation without requiring an optional graph; identify namespace import analysis as unavailable.
  - [x] List each selected interface and its explicitly included modules in generated project documentation without activating modules or implying that internal dependencies are exposed.
  - [x] Include API references for importable selected interface types without activating modules or adapters; list local non-importable types without broken references.
- [x] 13.6 Include project and module-authored Markdown alongside generated references, keep generated files in `docs/generated/`, and preserve authored files on regeneration. Verify documentation can be included from installed wheels and published as a self-contained static site without cloning or fetching source repositories.
  - [x] Reject a file or symbolic link at the project documentation root before modifying generated content.
  - [x] Reject incompatible destination and stale-path conflicts, including symbolic links, before deleting existing documentation; allow a removed generated file to become a directory.
  - [x] Package the optional documentation directory and its assets inside a generated module wheel.
  - [x] Copy installed module guides and assets into generated project documentation, link available indexes, remove previously copied files when modules disappear, and reject collisions with other files. A generated module wheel builds into a strict static site outside its source checkout.
  - [x] Locate documentation owned by the same distribution when its public facade is re-exported from another module.
- [x] 13.7 Integrate optional dependency graphs with project documentation while retaining independent graph generation and preserving the 0.4.0 LLM graph investigation in section 12.
  - [x] Explain which example diagrams are hand-written and distinguish generated source-import graphs from runtime call traces.
- [x] 13.8 Provide a skill that directs LLMs to current generated project references, authored module documentation, facade contracts, service and action types, settings and dependencies. Verify it works after a module is added or removed without a hand-maintained inventory; MCP is not required.
  - [x] Generate a discoverable project skill alongside the API reference, preserve an existing skill, and verify its instructions remain current after removing a selected module.
  - [x] Distinguish documentation refresh from `.env.example` regeneration in the generated skill, and verify documentation refresh preserves an existing example.
- [ ] 13.9 Design and verify a separately deployed module provider behind the same public facade contract. Keep the local monolith as the first milestone and do not claim remote transport works until a cross-process example passes.

## 14. Development rules — proposed for 0.4.0

- [x] 14.1 Move the FastSprout development rules into a dedicated `dev.rules` layer, including the `Service`, `Schema`, and `able` naming rules and the requirement for an explicit action or interface decorator on public action-group methods.
  - [x] Package the existing naming rules in the `fastsprout.dev.rules` Pylint plugin and verify them from an installed wheel without adding Pylint to runtime dependencies.
  - [x] Expose the existing module, service and REST checks through the development plugin.
  - [x] Move the remaining repository Pylint checks into the development plugin and allow project packages and installed FastSprout module dependencies in its import rule.
  - [x] Check the Schema suffix through inherited schema bases while preserving Entity, DTO, Event and Page naming.
- [x] 14.2 Preserve the existing checks and diagnostics when migrating the rules. Verify their use on framework code, examples, and external projects, including CI and editor integration, without introducing development-tool dependencies into application runtime.
- [x] 14.3 Enforce 100% test coverage and public API type completeness for generated projects and modular examples using the existing coverage and type-checking tools.
- [x] 14.4 Detect constants and type definitions outside their dedicated files, distinguishing type variables from constants. Apply the rules to generated projects and the modular example.
  - [x] Check constants, `Final`, type variables, explicit aliases, and capitalized implicit aliases in generated projects; verify diagnostics from installed wheels on Python 3.12–3.14.
  - [x] Enable the checks and resolve applicable declarations in the modular example.
- [x] 14.5 Detect schemas, entities, and services outside their dedicated files. Apply the rules to generated projects and the modular example.
  - [x] Check declaration locations in generated projects, including dataclass schemas, while preserving distinct DTO, Event, and Page types.
  - [x] Enable the checks and resolve applicable declarations in the modular example.
- [x] 14.6 Detect related files sharing a responsibility prefix and report a useful package grouping without conflating unrelated names.
  - [x] Report three or more files sharing a prefix, including test modules, in generated projects.
  - [x] Enable the check and review related modules in the modular example.

## 15. Reusable testing suites — proposed for 0.4.0

- [ ] 15.1 Provide reusable, typed DataS contract tests for project-defined services and valid domain data, covering enabled operations without duplicating test cases.
  - [x] Exercise create, get, exists, count, list, update, patch, upsert, and delete against an isolated service; verify a broken count fails the shared test.
  - [x] Enter a project-selected backend for each test using the service and synthetic entity samples without project-defined setup fixtures.
  - [x] Infer the entity from the test class type parameter and generate synthetic samples, with optional sample or fixture overrides.
  - [x] Check service, backend, and sample types with Pyright and mypy, and report missing test configuration with the development linter.
  - [x] Exercise bulk create, update, patch, upsert, and delete in the same default suite with distinct entity fixtures.
  - [x] Check filtered `find_all` queries and run only enabled operations, including services that cannot generate update samples.
  - [x] Derive built-in DataS test selection from operation names without skipping user-defined tests.
  - [x] Check generated field, synchronous, and asynchronous predicates against matching and non-matching entities on SQLite and an in-memory backend.
  - [x] Check equality and inclusive comparisons against generated values and declared numeric field bounds.
  - [x] Check equality filters for generated string and UUID entity fields, including matching and non-matching records when samples differ.
  - [ ] Cover the remaining query operations and schema projections with static typing.
  - [ ] Discover custom filters used by DataS services, generate typed inputs and matching/non-matching entities where possible, and verify query results directly through DataS; allow domain-specific sample overrides without mandatory registration or an interface adapter.
  - [x] Discover the DataS filter schema and generate inputs from its declared types and constraints; use the same schema for REST query parameters.
  - [x] Report statically invalid DataS `filter_schema` assignments with `invalid-datas-filter-schema`, including inherited services and annotated assignments.
  - [ ] Generate reproducible random values to check equality and inclusive bounds at, below, and above each boundary through DataS and REST.
  - [ ] Exercise declared min_length and max_length constraints with valid and invalid data, including aliases and supported collection types.
  - [x] Exercise gt, ge, lt, and le with valid samples, boundaries, and invalid generated values, including optional fields and aliases.
  - [x] Check that the automatic constraint cases cover every validation constraint declared by Field.
  - [x] Check missing identifiers for DataS get, delete, update, and patch.
  - [ ] Check missing required values, nullability, invalid types, and empty collections where the schema defines their behavior.
    Pydantic-validated entities check missing fields, nullability, incompatible inputs, and declared empty-length boundaries. Dataclass entities without runtime validation skip those checks; review custom validators and remaining collection cases before completing this task.
  - [ ] Support ordinary annotations such as `value: int = Field(ge=0)` in both Pyright and mypy while preserving existing `Field[int]` declarations and type safety. These declarations validate at runtime but the current Field descriptor is rejected as an `int`, `str`, or `UUID` assignment by Pyright.
  - [ ] Report statically identifiable missing Field constraint checks in the development linter, recognizing automatic and inherited tests.
  - [x] Report explicitly disabled inherited DataS field constraint checks in the development linter.
  - [x] Generate Decimal samples with inclusive ge/le bounds without failing on Hypothesis NaN comparisons.
  - [x] Generate optional Decimal samples with exclusive gt/lt bounds.
  - [ ] Support Decimal generation with additional constraints such as precision and multiples.
  - [ ] Demonstrate custom field filters and synchronous and asynchronous predicates with runnable examples, including a broken filter result detected by the shared tests.
- [x] 15.1a Provide reusable tests for a general Service and its actions, independent of REST, route paths, and other interface adapters.
  - [x] Document minimal runnable examples and distinguish contract checks from business assertions.
- [ ] 15.2 Provide reusable REST contract tests for exposed services, using the existing HTTP test client and project-supplied valid inputs.
  - [x] Exercise standard create, get, list, update, and delete routes; provide PATCH checks when a patch schema is configured and verify an unchanged update fails.
  - [ ] Cover bulk routes, custom request/read schemas, and services with selected operations.
    The shared REST suite discovers the service route, exercises enabled bulk routes and configured PATCH, and accepts generated entity samples. Entity, Pydantic request schema, and WriteDTO creation are covered; custom read projections and domain-specific request models still need broader coverage.
  - [ ] Check missing and malformed identifiers, default and generated filters, and valid, invalid, and boundary request values without requiring manual router setup.
    Create requests are checked against generated invalid inputs and valid boundaries, and GET checks missing and malformed identifiers. Boundary checks skip when the schema does not expose a model validator or other constraints prevent generating an isolated case. Generated filter requests cover defaults, entity values and valid numeric and length boundaries. Required custom fields without a matching entity field still need domain samples.
  - [ ] Check custom DataS filters exposed through REST using generated, typed request parameters and matching/non-matching data; permit overrides for domain rules.
- [x] 15.3 Demonstrate both suites in runnable examples, document extension and fixture isolation, and verify inherited tests execute and catch broken behavior.
