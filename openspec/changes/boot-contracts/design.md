# Design

## Context

The module/facade declaration baseline exists in commit 0660a9b. This increment publishes structural Adapterable, Bootable, and Hostable contracts for explicit adapter module selection and constructor-time composition, replacing the earlier Boot.include and run(adapter) design. See [proposal.md](proposal.md) for scope and [the spec](specs/boot-contracts/spec.md) for requirements. An isolated source snapshot passes the Boot/modular tests and contract checks without loading unaccepted runtime prototypes.

## Goals / Non-Goals

**Goals:** Explicit adapter/module composition, precise module and host types, structural implementations, and contracts importable without a Boot implementation.

**Non-Goals:** Runtime activation, resource management, middleware, discovery, concrete application adapters, examples, or generation tooling.

## Decisions

- Reuse Moduleable and Facadeable. A structural adapter composition contract must describe selected modules and async execution without mandatory framework inheritance or a closed transport enum. A plain callable alone no longer describes the complete composition requirement.
- Use `adapter.include(*modules)` for interface exposure. An unpacked collection may contain different module declarations. An adapter knows which declarations it selects before execution and retrieves their active facades from the host.
- Use `Boot(*adapters)` followed by `await boot.run()` as the sole public composition/lifecycle model. Do not keep `run(adapter)` as a second entry point. Concrete adapters perform automatic interface registration; users do not write coordinating coroutines or per-action forwarding handlers.
- Keep module inclusion on adapters only. Remove Boot.include from the target contract rather than preserving it for internal modules or settings. Boot derives activation roots from its adapters and resolves their configured dependencies.
- Preserve explicit per-module test settings and independent activation configuration as runtime requirements. Their concrete configuration entry point remains a runtime design task; do not invent a replacement registration method or duplicate settings across adapters in this protocol revision.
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

The shared catalog declaration implies one catalog activation in that Boot runtime. Independent requests retain their own invocation scopes. These runtime guarantees are specified in the parent `boot` capability and remain outside this protocol increment.

## Risks / Trade-offs

- Passing typing tests can be mistaken for working runtime activation. Mitigation: this change explicitly verifies interfaces only and carries no runtime implementation.
- A full epic plan can inflate a small code commit. Mitigation: stage only this change's artifacts with its protocol code; retain deferred requirements in separate pending planning work under epic #65.
- Unstaged runtime prototypes can conceal missing dependencies in a contract increment. Mitigation: verify the exact staged source against the committed baseline with an isolated interpreter and dependency environment.

## Migration Plan

Review the revised signatures, typing fixtures, and matching specification as one verified stage. Commit and archive only when requested. Runtime implementation remains a separate increment; no production deployment or data migration is part of this change.
