## 1. Invocation scope lifetime

- [x] 1.1 Prevent late tasks from reusing closed invocation caches and resource stacks; verify synchronous and asynchronous parents, resource cleanup and cancellation.

- [x] Allow concurrent independent acquisition of uncached resources while retaining sharing and cleanup for cached providers.

- [x] Close async resources that finish opening after the invocation exits.

- [x] Reject late synchronous and asynchronous acquisition on closed invocation and module resource stacks.
- [x] Expire cached values held by an in-flight child after invocation cleanup.
- [x] Evict cached yield resources when they finish closing, including when another cleanup handler is still running.
- [x] Report missing yield resource scopes as framework errors without breaking RuntimeError handlers.
