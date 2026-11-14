# Proposal

## Why

Adapters need explicit module selection and a shared Boot lifecycle without depending on a runtime implementation. The accepted composition is now `adapter.include(*modules)`, `Boot(*adapters)`, and `await boot.run()`. Revise the protocol plan to match that decision and keep it separate from the runtime roadmap.

## What Changes

- Revise structural Boot contracts and their public exports for constructor-time adapter composition and parameterless asynchronous run.
- Specify variadic adapter module selection and minimal typed host access, with no second module inclusion API on Boot.
- Verify independent compatible adapters, unpacked heterogeneous module selections, and accepted/rejected composition calls with both type checkers.
- Keep runtime activation, DI changes, lifecycle execution, concrete adapters, and tooling outside this change.

## Capabilities

### New Capabilities

- `boot-contracts`: Public, structurally typed interfaces for explicit adapter/module composition and Boot lifecycle access.

### Modified Capabilities

None. Runtime requirements remain deferred under the existing modular epic #65.

## Impact

The increment contains the Adapterable, Bootable, and Hostable protocol exports, mirrored typing tests, and these OpenSpec artifacts. It replaces the superseded Boot.include and run(adapter) contracts without adding dependencies or runtime implementations. The broader modular/Boot runtime and adapter roadmap stays outside this code stage.
