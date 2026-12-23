## 1. Context isolation

- [x] 1.1 Resolve the same context schema independently during nested module activation, while preserving cycle detection for synchronous and asynchronous providers and concurrent resolution within one invocation. Verify nested module calls across independent hosts and clear inherited resolution state after errors and cancellation.
- [x] 1.1a Detect synchronous and asynchronous provider recursion per invocation, allow nested module activation to resolve its own context, and clear inherited resolution state after provider failure or cancellation.
- [x] 1.2 Type synchronous, asynchronous, and yielding context providers in the existing resolver protocol and verify compatibility with existing structural implementations and resource cleanup on success, failure, cancellation, and module startup failure.
- [x] 1.3 Raise framework errors for invalid context requests while preserving existing Python exception compatibility and reporting both types for incompatible values.

- [x] Preserve invocation context across module-owned dependency resolution and verify concurrent cleanup.
