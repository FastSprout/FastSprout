# Proposal

## Why

Adapters need explicit module selection and a shared Boot lifecycle without depending on a runtime implementation. The accepted composition is now `adapter.include(*modules)`, `Boot(*adapters)`, and `await boot.run()`. Revise the protocol plan to match that decision and keep it separate from the runtime roadmap.

## What Changes

- Revise structural Boot contracts and their public exports for constructor-time adapter composition and parameterless asynchronous run.
- Specify variadic adapter module selection and minimal typed host access, with no second module inclusion API on Boot.
- Keep settings in the owning module as an optional, already constructed instance. Boot and adapters accept their declared composition without separate module-settings arguments or a global settings collection.
- Use Module(Facade, settings) with settings: S | None = None. Preserve the supplied instance and its concrete type; remove settings_factory and create_settings.
- Add optional module-owned configure(injector) for provider bindings through the existing DependencyInjector. Declaration stores the callback without executing it; Boot activation remains deferred.
- Verify independent compatible adapters, unpacked heterogeneous module selections, and accepted/rejected composition calls with both type checkers.
- Keep runtime activation, DI changes, lifecycle execution, concrete adapters, and tooling outside this change.

## Capabilities

### New Capabilities

- `boot-contracts`: Public, structurally typed interfaces for explicit adapter/module composition and Boot lifecycle access.

### Modified Capabilities

None. Runtime requirements remain deferred under the existing modular epic #65.

## Impact

The increment contains Adapterable, Bootable, and Hostable contracts, optional settings instances and passive native DI configuration in Module and Moduleable, mirrored tests, and these OpenSpec artifacts. It replaces the superseded Boot.include and run(adapter) contracts without adding dependencies. Boot activation and concrete adapters remain outside this code stage.
