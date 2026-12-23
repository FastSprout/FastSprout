## 1. Context-preserving resource cleanup

- [x] 1.1 Close synchronous and asynchronous resources acquired by an awaited child in their original context, preserving child errors and cancellation; verify same-context behavior and error chaining.
- [x] 1.2 Support resources requiring cleanup in the exact task that acquired them.
- [x] 1.3 Verify that reuse of a dependency across task boundaries does not return a closed resource.
