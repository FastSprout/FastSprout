# Proposal

## Why

Track the modular monolith and its path to separate processes under one epic. Record verified implementation in its own OpenSpec changes and keep pending work visible here.

## What Changes

- Replace the separate checklist with this change under the existing [modular epic #65](https://openproject.3dcra.eu/work_packages/65).
- Specify explicit `adapter.include(*modules)`, `Boot(*adapters)`, and parameterless `await boot.run()` composition with minimal typed Hostable access. Module inclusion belongs to adapters; Boot has no separate include operation. The boot-contracts increment verifies the protocols, and module-composition verifies local execution.
- Specify ready adapters that automatically register interface declarations on native actions and groups, including REST, MCP, CLI, TUI, and events, without hand-written forwarding handlers.
- Require `.datas` as the DataS declaration on every interface, with shared service settings and an operation selection for each interface.
- Specify concurrent adapters sharing one activation of each selected module, with isolated invocation scopes and coordinated shutdown.
- Plan one Boot entry point that loads modules declared in Python, selects the execution mode and starts REST without an application-specific server wrapper. Module-owned settings and business code stay independent of the selected mode.
- Plan a combined environment example, optional project documentation and a skill that directs LLMs to current project and module documentation.
- Link verified monolith, packaging, scaffolding, CI, and documentation work to the remaining interface, middleware, remote execution, and graph milestones.
- Record verified baseline work separately from unaccepted prototypes and superseded contracts. Preserve historical evidence and reopen tasks whose target contract has changed.
- Remove the obsolete checklist and its configuration references after migration. Do not change runtime code as part of this planning migration.

## Capabilities

### New Capabilities

- `boot`: Explicit adapter/module composition, concurrent interface execution, shared activation, settings, discovery, and resource ownership.
- `modular`: Public module declarations, typed facades, package installation, dependency boundaries, and compatibility.
- `module-execution`: Native groups/use cases, declarative interface bindings and automatic adapter registration, middleware, context, lazy resources, and process-independent execution.
- `module-tooling`: Module project generation, the Boot CLI, automatic Git/hooks setup, and generated CI.
- `module-inspection`: Public help, optional documentation, and dependency/code graphs for developers and LLM navigation, proposed for 0.4.0.

### Modified Capabilities

None. No main OpenSpec capabilities have been recorded yet. These deltas distinguish the committed declaration baseline and local runtime from requirements awaiting implementation.

## Impact

- Planning: `openspec/changes/modular-boot/` becomes the requirements and progress record; `openspec/config.yaml` points to it.
- Contract code scope: `src/fastsprout/boot/protocols/`, public exports, mirrored typing tests, and the existing import-linter boundary, verified separately through boot-contracts.
- Deferred code scope: ready adapters, middleware, remote provider selection and compatibility, optional graph tooling, and a measured post-1.0 core.
- Dependencies: this migration adds none. Future dependencies must be justified by their specific increment.
- Existing tasks: Boot #72 and subtasks #198-#211 stay associated with epic #65; this is not a second epic.
