# Design

## Context

The module/facade declaration baseline exists in commit 0660a9b. This increment publishes structural Adapterable, Bootable, and Hostable contracts and optional module-owned settings instances, replacing the earlier Boot.include and run(adapter) design. See [proposal.md](proposal.md) for scope and [the spec](specs/boot-contracts/spec.md) for requirements. The isolated source snapshot excludes unaccepted runtime prototypes.

## Goals / Non-Goals

**Goals:** Explicit adapter/module composition, precise module and host types, optional module-owned settings instances, structural implementations, and contracts importable without a Boot implementation.

**Non-Goals:** Boot runtime activation, resource management, middleware, discovery, concrete application adapters, or generation tooling.

## Decisions

- Reuse Moduleable and Facadeable. A structural adapter composition contract must describe selected modules and async execution without mandatory framework inheritance or a closed transport enum. A plain callable alone no longer describes the complete composition requirement.
- Use `adapter.include(*modules)` for interface exposure. An unpacked collection may contain different module declarations. An adapter knows which declarations it selects before execution and retrieves their active facades from the host.
- Use `Boot(*adapters)` followed by `await boot.run()` as the sole public composition/lifecycle model. Do not keep `run(adapter)` as a second entry point. Concrete adapters perform automatic interface registration; users do not write coordinating coroutines or per-action forwarding handlers.
- Keep module inclusion on adapters only. Remove Boot.include from the target contract rather than preserving it for internal modules or settings. Boot derives activation roots from its adapters and resolves their configured dependencies.
- Keep settings in the owning module. Moduleable[F, S].settings exposes S | None as a read-only property. Boot and adapter APIs do not receive separate settings values or collect them for type-based matching.
- Use Module(Facade, settings) with settings: S | None = None. The caller constructs and validates settings with any required arguments using the existing BaseSettings model. Module stores that exact instance without constructing, copying, or replacing it. Omitting settings means no configuration, not an implicit BaseSettings instance. Remove settings_factory and create_settings from the implementation and protocol.
- Preserve exact facade/settings types, including optional settings narrowing. Reuse the existing typing_extensions TypeVar default pattern for Python 3.12 compatibility: Module(Facade) has a known BaseSettings settings parameter without adding constructor overloads or losing types.
- Boot coordinates module lifetime. Explicit test configuration belongs to module composition. This increment declares module-owned native DI configuration; actual activation and binding remain pending, without a Boot settings parameter or a parallel configuration protocol.
- Keep provider bindings in an optional module-owned configure(injector: DependencyInjector) -> None callback. It registers public group and use-case implementations through dependency_providers; declaring or inspecting the module only stores the callback. The runtime will bind the module's settings instance and then invoke this callback on its activation-local injector. There is no module.bind/provide method, second injector, or per-method facade declaration. Lifespan handling remains outside this increment.
- Retain Hostable's activity and typed facade access. Adapters do not own host startup/shutdown. Boot collects their declarations, owns shared module activation, and coordinates adapter execution and cleanup.
- Adapterable exposes include(*modules), a read-only modules sequence of Moduleable[Facadeable, BaseSettings], and async __call__(host: Hostable) -> None. The existing read-only Moduleable contract is covariant, so heterogeneous selections retain their original declaration types without Any, casts, or a second module protocol. The collected sequence exposes only the capabilities needed for activation planning.
- Bootable declares construction with *adapters: Adapterable and async run() -> None. Constructor typing also works through type[Bootable]; compatible concrete adapters and Boot classes need no framework inheritance. Successful lifecycle completion returns None. Command results belong to their adapter; a CLI adapter must propagate failures rather than return an ignored exit result. Concrete CLI exit handling remains in its own adapter increment, without a generic or aggregate Boot result API.
- Place contracts in protocols/, export them through the package, and reuse the existing TypeChecker helper for positive/negative mypy and basedpyright cases. Verify the index snapshot so unstaged prototypes cannot supply missing dependencies.

Target usage; concrete Boot and transport adapters are not supplied by this contract-only increment:

```python
modules = (catalog_module, orders_module)

web = Web(host="127.0.0.1", port=8000)
web.include(*modules)

mcp = MCP(host="127.0.0.1", port=8001)
mcp.include(catalog_module)

boot = Boot(web, mcp)
await boot.run()
```

Settings remain in the module declaration:

```python
catalog_module = Module(
    CatalogFacade,
    CatalogSettings(tenant_id=42, namespace="catalog"),
)
web.include(catalog_module)
boot = Boot(web)
```

The explicit CatalogSettings(...) expression constructs and validates configuration before Module receives it. Module(CatalogFacade) and Module(CatalogFacade, None) both store None without constructing configuration. Tests can construct their own settings instance without changing the environment. Module construction, inspection, and adapter inclusion do not create settings or start services. Passing the module to adapters does not forward a separate settings object through the layers. Boot activation and DI binding remain deferred.

The shared catalog declaration implies one catalog activation in that Boot runtime. Independent requests retain their own invocation scopes. These runtime guarantees are specified in the parent `boot` capability and remain outside this protocol increment.

Provider configuration reuses the native group/use-case types demonstrated in the mirrored module tests:

```python
def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[PricingServiceable] = PricingService
    injector.dependency_providers[PrepareQuoteable] = PrepareQuote


pricing_module = Module(
    Public,
    Settings(unit_price=Decimal("7.25")),
    configure=configure,
)
```

The tests bind each declaration's supplied settings to a separate native injector, invoke its callback, and resolve its facade. They exercise the existing service and use case with different prices, without a Boot runtime or global settings mutation. Ordinary Module(Facade, settings) remains valid when no additional provider bindings are needed.

## Risks / Trade-offs

- Passing settings and typing tests can be mistaken for working Boot activation. Mitigation: verify instance ownership separately and keep the Boot lifecycle/DI implementation tasks pending.
- A full epic plan can inflate a small code commit. Mitigation: stage only this change's artifacts with its protocol code; retain deferred requirements in separate pending planning work under epic #65.
- Unstaged runtime prototypes can conceal missing dependencies in a contract increment. Mitigation: verify the exact staged source against the committed baseline with an isolated interpreter and dependency environment.

## Migration Plan

Review the revised signatures, optional module settings, tests, and matching specification as one verified stage. Commit and archive only when requested. Boot runtime implementation remains a separate increment; no production deployment or data migration is part of this change.
