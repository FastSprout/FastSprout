# Tasks

This is the progress record for epic #65. The verified local monolith uses adapter.include(*modules), Boot(*adapters), and parameterless run(). Individual change records contain acceptance evidence. Later groups are deferred increments, not permission to implement the entire roadmap.

## 1. Verified declaration and composition contracts

- [x] 1.1 Publish minimal module/facade declarations, structural protocols, public help, and native group/use-case typing without Operation or bind APIs; verified in commit 0660a9b and the Boot/modular regression suite.
- [x] 1.2 Publish structural Adapterable with read-only modules, variadic include, and async execution; Bootable has constructor composition and run() -> None without include; Hostable retains active/get with explicit exports.
- [x] 1.3 Verify independent structural composition, heterogeneous unpacked module selections, invalid modules/adapters, precise host access, and rejection of Boot.include and run(adapter) with both mypy and basedpyright.
- [x] 1.4 Verify the revised isolated contract source without unstaged runtime prototypes; 11 Boot/modular tests, Ruff, Pylint, mypy, basedpyright, 100% Boot type completeness, and all 13 import contracts pass; matching staging is tracked in boot-contracts task 1.5.

## 2. OpenSpec migration

- [x] 2.1 Record the five capability deltas, design decisions, task traceability, and deferred milestones; verified strict OpenSpec validation and complete coverage of former task groups #72 and #198-#211.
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
  Annotated fields and bound methods reject re-exports; same-class instances and calls through A's facade retain their own settings. Property timing and non-weak-referenceable groups remain open.
- [x] 3.4e1 Reject re-exported weak-referenceable groups while allowing calls through the owning facade; verify separate group instances retain their own settings.
- [ ] 3.4f Allow independent hosts to configure an internal dependency without global mutation, an extra adapter, or exposing the dependency through the consumer's adapter; verify concurrent hosts use different settings.
- [x] 3.5 Validate missing dependencies and cycles before side effects, start dependencies first, and unwind in reverse order; tests cover absent distributions, missing local providers, cycles, and partial startup failure. Malformed entry-point handling is tracked separately in 3.5d.
- [x] 3.5a Report malformed dependency metadata as a FastSprout error before activation; verified by the boot-invalid-dependency-metadata change.
- [x] 3.5b Ignore unused ambiguous entry points while rejecting ambiguous selected facades and required implementations before activation; verified by the boot-unrelated-ambiguous-packages change in commit 10e1928.
- [x] 3.5c Verify dependency-first startup and reverse resource cleanup, including partial consumer startup failure. The separate module-composition increment covers normal shutdown, startup failure, and cancellation with its original error.
- [ ] 3.5d Handle malformed installed entry-point metadata without blocking unrelated modules or silently omitting required modules.
  Verified that unrelated damage does not block inline modules, and that required distributions with invalid metadata fail before activation. A directly selected facade with no readable ownership link remains unresolved.
- [x] 3.5e Reject an unclosed required FastSprout entry-point header with trailing text when no contract is readable, without blocking unrelated modules or confusing similarly named entry-point groups.
- [x] 3.5f Report an unclosed contract or implementation header in a required package even when another contract entry is readable.
- [x] 3.5g Reject module entry-point headers with trailing text in required packages, including when another contract entry is readable, without blocking unrelated modules.
- [ ] 3.6 Protect saved group methods and functions, aliases, individual use cases, and old facade handles after shutdown/restart; verify rejection occurs before new dependencies are resolved and instances of the same group class retain their own settings.
  Installed A/B wheels verify that restarting Boot reloads A's settings and leaves both previous facades unusable for their actions. Structural property actions and non-weak-referenceable groups remain open.
- [ ] 3.6a Optionally report statically detectable calls through groups or methods after their module context has closed; runtime checks remain required without a linter.
- [ ] 3.7 Preserve lazy and streaming resource lifetimes using existing scopes; test completion, early close, failure, cancellation, pending consumption after shutdown, and actual DataS lazy results.
  Verified SQLite query and bulk stream cleanup, including suspended streams at Boot shutdown, against the installed framework wheel on Python 3.12–3.14. The task-affine worker regression tests cover exhaustion, explicit close, and abandoned iteration without expected failures. Rerun installed-wheel checks when changing the stream boundary.
- [x] 3.7a Verify a synchronous iterator propagates the original consumer error during streaming.
- [x] 3.7b Keep dependency-injector imports within the repository's module-size limit without changing resolution behavior.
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
- [ ] 3.7v Fix synchronous invocation of async callables with an active event loop: execute the coroutine, propagate its result and errors, and avoid unawaited coroutine warnings.
- [x] 3.7w Preserve ValueError compatibility for invalid step declarations and cases while reporting FastSprout errors before the pytest boundary.
- [x] 3.7x Preserve the first validation error when a later part of a step format is malformed.

## 4. Facades, imports, and local B -> A

- [ ] 4.0 Reject business actions declared as facade methods at runtime and in the module boundary linter. Keep separately implemented actions and services exposed as facade fields; migrate existing examples and tests to this contract.
- [x] 4.0a Migrate Boot action delivery, context and suspended-stream tests, and modular group-settings and resource-cleanup tests to separate facade action fields. Verify settings, concurrent contexts, stream lifetime and cleanup remain covered.
- [x] 4.0b Migrate concurrent resource, shared-context, group-resource and DataS stream-lifetime tests to separate facade actions or groups; preserve their resource ownership and cleanup checks.
- [x] 4.0c Migrate action provider override and class-action ownership tests to separate facade actions, preserving module settings and dependency isolation checks.
- [ ] 4.0d Check class-method dependencies on an exposed action group: `Depends(Group.method)` currently resolves a different group instance from the one exposed by the facade. Preserve intended dependency and cleanup behavior when migrating the facade dependency tests.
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
- [x] 4.0g Preserve outer generator decorators without resolving an already-injected stream twice, while still resolving dependencies explicitly declared by a decorator.
- [ ] 4.0h Bind exposed group actions to their module, reject forwarding them to another module, and release their ownership when activation fails. Support groups with `__slots__` without requiring `__weakref__`.
- [x] 4.0h1 Bind exposed methods of weak-referenceable groups, including decorated and partial actions, and roll back ownership after a failed activation. Slotted groups remain in 4.0h.
- [x] 4.0h2 Bind a captured action from a group with `__slots__ = ()` through the action handle. Keep module settings and ownership while the handle exists, and reject a saved action after shutdown. Exposing the group object itself remains in 4.0h.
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
- [ ] 5.2 Add middleware around native groups and individual use cases with defined ordering and result/error access; test nested ordering and exactly-once cleanup, including failures and cancellation.
- [ ] 5.3 Integrate middleware with adapters without bypassing or duplicating invocation boundaries; verify each boundary's execution count and DataS stream cleanup.

## 6. Packaging, discovery, and standalone examples

- [x] 6.1 Update standalone A/B distributions, py.typed, dependencies, and extras; install real wheels and verify base A imports without local runtime dependencies and B[runtime] does not implicitly force A[runtime].
- [x] 6.2 Validate Python ranges, dependency versions, explicit local-source names/versions, and extra selection using standard package metadata/resolution; verify successful and conflicting installations with actionable diagnostics.
- [x] 6.2a Update the example lockfiles for the current local Modular dependency metadata and verify their import checks.
- [x] 6.2b Point package and site documentation links to fastsprout.dev and the primary source repository to GitLab; keep examples runnable from the published documentation.
- [x] 6.2c Keep README-based documentation generation aligned with the published logo and examples links.
- [x] 6.2d Regenerate the documentation home page after the source links move to GitLab.
- [x] 6.2e Package `TestRest` with the REST and shared testing extras, and verify lifespan state and cleanup with an ordinary FastAPI application.
  GitLab documentation checks and Pages install the REST extra for the API reference and REST examples.
- [ ] 6.3 Update standard entry-point discovery for the accepted API and explicit provider selection; verify discovery has no activation side effects and a selected remote provider blocks local implementation imports.
- [x] 6.4 Migrate module_service_a/module_service_b to the accepted API. On Python 3.12–3.14, fresh environments installed FastSprout and B from local wheels, resolved A as B's dependency, and passed all 26 example tests per version with no source checkout on the import path. The tests cover the B -> A quote, concurrent invocation cleanup, and closed facade rejection.
- [x] 6.5 Review examples for readable default structure and real implementations; verify there are no mandatory ModuleInfo/describe operations, empty layers, .py.example files, shared external startup scripts, or deployment-mode branches.

## Code organization and review

- [x] Group Core dependency-stream implementations and their tests by responsibility without changing runtime behavior.
- [ ] Group the existing Common source and REST exception prototype by responsibility; verify coverage and import boundaries.
- [ ] Deferred: design and implement automatic PATCH for CRUD services later. The previous requirements and unresolved validation cases are in [future-auto-patch.md](future-auto-patch.md); they are not part of the current REST implementation.
- [ ] Fix the prototype standalone SSE generator exposed as a facade field: on Python 3.14 and FastAPI 0.166 the facade instance is supplied instead of its integer lifespan dependency, in both Boot and external ASGI execution.

## 7. Application adapters and process separation before 1.0.0 — deferred

- [x] 7.0a Group existing Common action-type inspection with method inspection while preserving declaration behavior.
- [x] 7.0b Export shared binding and class-method helpers from their owning Common module.
- [x] 7.0c Group Common binding tests by behavior within the module-size limit.
- [x] 7.0d Keep Boot selection and Modular receiver tests compatible with import and test-phase lint rules.
- [ ] 7.1 Implement lightweight interface declarations for native function actions and groups, including @action classes, Service, and DataS; verify stacking, group defaults, member refinements, bound signatures, help, direct-call typing, and inspection without concrete transport SDK imports.
- [x] 7.1a Preserve module settings, explicit action dependencies, inherited class binding, and operation metadata when an interface group exposes an async class method decorated with `@action`.
- [x] 7.1b Read shared wrapped action metadata once while preserving repeated explicit declarations, including repeated use of the same binding object.
- [x] 7.1b1 Count each explicit Common declaration once across the source and bound callable, even when the callable was captured before a later declaration. Preserve two declarations of the same binding object.
- [x] 7.1c Prepare inherited async methods and generators in interface groups with module settings and Python receiver binding, without wrapping existing action-group streams twice.
- [x] 7.1c1 Preserve module settings for synchronous group methods and generators called with their receiver as a keyword argument.
- [x] 7.1c1a Run declared group and class-action dependencies for methods whose receiver has any valid Python name, without applying those dependencies to standalone functions.
- [x] 7.1c1a1 Preserve resolved annotations on already supplied arguments in dependency binding results.
- [x] 7.1c1a2 Propagate errors raised by annotation metadata on supplied arguments.
- [x] 7.1c1c Preserve cached synchronous methods and their module dependencies when declaring the whole group or decorating the method explicitly.
- [x] 7.1c1d Preserve module settings for individually declared synchronous methods and generators with any receiver name, including cached methods and keyword receivers.
- [ ] 7.1c3 Preserve Python receiver binding and typing for an individually decorated `@action` method whose receiver is not named `self`, without rebinding separately declared action fields or breaking static methods in either decorator order.
- [x] 7.1c3a Bind an individually decorated method at runtime without rebinding separately declared action fields or static methods.
- [x] 7.1c3b Bind an action assigned after class creation when the class is later prepared as an action group.
- [x] 7.1c3c Preserve receiver binding for an explicit FunctionAction assigned after class creation.
- [x] 7.1d Resolve explicitly provided dependencies added by decorators around async stream actions, including inherited group methods, while retaining forwarding order, the public signature and distinct interface bindings.
- [x] 7.1e Preserve explicit repeated interface bindings when a wrapped action gains declarations after its wrapper is created.
- [x] 7.1f Preserve an action's existing interface bindings when a `__wrapped__` link is assigned after the action was declared, without duplicating metadata on prepared class methods.
- [x] 7.1g Accept `@action` around a static method, preserving action dependencies, module settings, type checking and interface bindings in either decorator order.
- [x] 7.1g1 Keep the static-method example title and navigation in sync with generated documentation.
- [x] 7.1g2 Share the section layout between the example index and sidebar, so generated REST examples appear under Interfaces / REST in both.
- [x] 7.1h Describe bound actions in Common without a transport dependency, including typed inputs, group operation defaults and action overrides, hierarchy, stream items and framework errors for invalid signatures.
- [x] 7.1i Inspect actions wrapping callable instances and partial callable streams, preserving their typed signatures through Boot.
- [x] 7.1i2 Prepare generator actions and static and class methods in Common, preserving their Python receiver behavior and existing declarations.
- [x] 7.1j Declare REST methods, query and WebSocket metadata on native actions and groups without importing an HTTP server; retain typed status names.
- [x] 7.1j1 Verify REST declarations remain usable when the optional FastAPI dependency is unavailable.
- [x] 7.1k Lint interface decorator order and incompatible REST method stacks while allowing the GET/query pair.
- [x] 7.1k1 Follow unambiguous assigned decorator aliases in the interface-order and REST-stack linter without treating shadowed names as framework decorators.
- [x] 7.1l1 Bind externally defined class methods and static streams exposed through facade fields without allowing business methods in the facade.
- [ ] 7.2 Implement the FastAPI REST adapter's automatic registration for explicitly included modules and public group/subset/use-case declarations; verify real requests call the same native actions with their existing schemas, DI, and middleware and require no hand-written forwarding endpoints.
- [ ] 7.3 Define serializable context fields and reconstruction for request/response and events; verify runtime resources/caches stay local and no unsupported context values cross the boundary.
- [ ] 7.4 Define public schema/event/enum/error/service compatibility and deployed-provider checks; verify incompatible contracts fail explicitly and local pip versions are not treated as proof of remote compatibility.
- [ ] 7.5 Run the same complete installed module artifact in a monolith and two real processes before 1.0.0; verify B -> A business results, public errors, cancellation, context propagation, and compatibility using configuration changes only.
- [ ] 7.6 Implement the ready MCP adapter with automatic tool registration and shared runtime ownership, including HTTP operation and mounting with web; verify real tool calls reuse public actions without forwarding tools or a second module activation.
- [ ] 7.7 Implement the ready Typer CLI adapter with automatic command registration; verify typed arguments, async invocation on the active runtime, the agreed exit-result contract, and cleanup without forwarding commands or nested event loops.
- [ ] 7.8 Implement the ready TUI adapter's basic input forms and result views from action contracts; verify interactive invocation, input validation, group selection, and cleanup without mandatory hand-written forwarding forms.
- [ ] 7.9 Implement the ready events adapter with automatic subscription registration using existing event capabilities; verify payload mapping to native actions, invocation context, outputs/errors, and cleanup without forwarding event handlers.

## 8. Boot configuration and operations — deferred

- [ ] 8.1 Add module-owned environment configuration and named connection/session factories using existing primitives; document and test the single-connection default, explicit multi-connection lookup, invalid names, and startup validation without a Boot settings registry.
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
- [x] 9.4 Initialize Git and install standard prek hooks by default, reusing an existing repository root with per-project configuration; verify a real invalid commit is rejected without manual prek install, with no nested .git or custom dispatcher, and explicit opt-out works.
- [x] 9.5 Generate from an installed wheel for multiple valid project names and selected layers; verify clean dependency resolution, lock, installation, execution, package builds, and project checks without parent environments or inaccessible paths.

## 10. Generated GitLab CI and GitHub Actions — deferred

- [x] 10.1 Update both generated workflows using metadata-compatible Python matrices and relevant lint/format/typing/import/test/package checks with reports and artifacts; validate their syntax and equivalent local commands.
- [x] 10.2 Avoid duplicate review pipelines and repeated full tests for verified development-to-main merges and tags, while keeping docs opt-in; verify the relevant event/ref combinations.
- [ ] 10.3 Verify actual generated projects in both remote CI providers when execution is authorized; record successful runs and rejection of a representative invalid change separately from local checks.

## 11. Optional inspection tooling — deferred

- [ ] 11.1 Generate dependency graphs using shared import-linter/Grimp data and module declarations; verify consumer/provider direction, real internal structure, declared-versus-used edges, cycles, unresolved dependencies, export violations, and source locations.
- [ ] 11.2 Choose a standard graph format/renderer and provide deterministic output independent of docs; verify repeatable generation without module activation, adapter execution, or secret reads, with optional CI/docs embedding.
- [x] 11.3 Migrate optional docs to the accepted public API with guides, assets, and full API coverage; verify hand-written guides survive regeneration and installation/runtime/default CI remain independent of docs tooling.
- [x] 11.4 Generate configuration.md and environment examples exclusively from settings definitions/defaults through pydantic-settings-export; verify a build with environment secrets does not reveal those values or activate modules.

## Workflow follow-up

- Review each explicitly selected increment and its exact staged checks before committing; commits, pushes, publication, and archival remain separate user instructions.
- Archive only when the tracked accepted scope is complete; do not describe historical prototypes or local-only checks as completed runtime/remote acceptance.
- After 1.0.0, continue [core task #211](https://openproject.3dcra.eu/work_packages/211): benchmark stable Python execution, select Go/Rust and an integration boundary from measured bottlenecks, implement critical paths, and demonstrate improvements while preserving the Python API, typing, async/lazy/stream semantics, dependency/context lifetimes, and ordinary supported-platform wheels.

## 12. LLM-oriented code graphs — proposed for 0.4.0

- [ ] 12.1 Define a machine-readable graph contract for distribution dependencies, public facade symbols and typed relationships, with source locations and provenance. Evaluate JSON and standard graph formats before choosing one.
- [ ] 12.2 Generate the module and public-facade views using existing metadata and inspection facilities without activating modules, reading secrets or requiring documentation tools. Verify deterministic output and source navigation.
- [ ] 12.3 Investigate statically observed imports and calls, distinguish them from declared dependencies, and document unresolved dynamic calls and analysis limits. Decide the supported call-analysis scope before implementation.
- [ ] 12.4 Verify representative A/B modules, typed contracts and dependency-only packages, and document how an LLM and a developer use the output.

## 13. Unified startup, project settings and documentation — planned

- [x] 13.1 Allow a module to declare a settings class, constructed at activation, or an explicit instance. Verify required values, deferred construction, repeated activation, Boot interfaces, and settings injection into actions, Service and DataS.
- [x] 13.1a Include invalid field names and validation codes in settings errors without including environment values.
- [x] 13.1b Use module-owned settings declarations in the A/B example and verify both environment configuration and explicit test settings.
- [x] 13.1c Document activation-time settings and include the generated module directly in Boot examples.
- [x] 13.1d Verify both type checkers accept module settings classes through the Boot adapter protocol.
- [ ] 13.2 Add a Typer Boot command that selects the execution mode for modules declared in Python code, without listing modules on the command line. Define startup parameters with pydantic-settings. Verify dependency ordering, selecting B without exposing its dependency A, shared activation for multiple interfaces, diagnostics and coordinated shutdown. Application declaration and mode syntax are open.
- [ ] 13.3 Connect REST to Boot startup with a usable server configuration and no handwritten application entrypoint. Verify native FastAPI routes and lifespan remain available, server settings stay separate from module settings, and each worker opens and closes its own activation. Define a separate point for once-before-all-workers work.
- [ ] 13.4 Implement optional combined project `.env.example` and settings-reference generation using pydantic-settings-export, covering selected modules and their activated dependencies. Verify isolated defaults, required fields, package ownership, collision diagnostics and absence of runtime environment values or secrets.
- [ ] 13.5 Generate optional project documentation from installed module public facades, services, actions, contracts, settings, dependencies and selected interface documentation. Generate service references by default with an opt-out, preserving typed signatures without inventing undocumented business rules.
- [ ] 13.6 Include project and module-authored Markdown alongside generated references, keep generated files in `docs/generated/`, and preserve authored files on regeneration. Verify documentation can be included from installed wheels and published as a self-contained static site without cloning or fetching source repositories.
- [ ] 13.7 Integrate optional dependency graphs with project documentation while retaining independent graph generation and preserving the 0.4.0 LLM graph investigation in section 12.
- [ ] 13.8 Provide a skill that directs LLMs to current generated project references, authored module documentation, facade contracts, service and action types, settings and dependencies. Verify it works after a module is added or removed without a hand-maintained inventory; MCP is not required.
- [ ] 13.9 Design and verify a separately deployed module provider behind the same public facade contract. Keep the local monolith as the first milestone and do not claim remote transport works until a cross-process example passes.
