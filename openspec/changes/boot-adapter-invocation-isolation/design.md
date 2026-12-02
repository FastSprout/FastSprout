# Design

Boot creates adapter tasks with the existing dependency cache, resource stack and argument bindings detached from the caller. The caller's context is restored when the adapters finish, and normal nested action calls inside each adapter continue to use the existing dependency scopes. No new cache or injector is introduced.

Module-owned action providers and complete cross-module isolation remain in modular-boot task 3.4.
