## Decision

Associate each active provider resolution with the existing invocation's dependency cache. A cache-local identity distinguishes independent invocations without changing context values or their public API. Synchronous and asynchronous providers share the same recursion guard, entered before an asynchronous caller waits for the context lock. Its shared active marker is cleared when resolution ends, so copied task contexts cannot retain a finished resolution after an error or cancellation. A cycle error inherits both FastSproutError and RuntimeError, preserving existing RuntimeError handlers.

The existing dependency resolution protocol accepts provider callbacks returning a schema, an awaitable schema, or a synchronous or asynchronous generator yielding a schema. This matches the existing Context runtime and retains structural compatibility with existing synchronous implementations. Generator resources use the native dependency resource scope and close when the action finishes.

Context configuration errors inherit both FastSproutError and their existing Python exception type. Incompatible values report expected and actual types.

## Remaining issue

An inherited active marker also rejects an independent child task that requests the same value while the provider finishes. Restricting the guard to one task makes that case work, but a provider awaiting a child that needs the same value then deadlocks. The guard must distinguish these cases before this change is complete.
