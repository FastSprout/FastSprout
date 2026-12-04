## Why

Starting a module from a context provider opens an independent invocation, but the current cycle guard mistakes its context provider for recursion when both use the same schema.

## What Changes

- Scope synchronous and asynchronous context-provider cycle detection to the active invocation.
- Preserve cycle detection within the same invocation and context isolation between invocations.
- Clear completed or failed resolutions in task contexts copied during provider execution.
- Report cycles as FastSprout errors while retaining compatibility with RuntimeError handlers.
- Type context providers that return schemas directly, asynchronously, or through a yielding resource.
- Verify resource cleanup on successful and unsuccessful execution.
- Report invalid context requests as framework errors while retaining Python exception compatibility.
