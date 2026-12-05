# Tasks

- [x] Create the typed facade and test isolated construction and resource cleanup.
- [x] Resolve supplied settings subclasses through their settings base types and verify independent Boot runs.
- [x] Use the owning activation's settings for native facade methods and reject saved calls after close.
- [x] Preserve the owning activation when a bound facade method is injected as a dependency.
- [x] Preserve the opening module's configuration when a nested action resource closes.
- [x] Bind public native function actions to their facade activation, preserving independent settings and invalidating saved actions after shutdown.
- [x] Bind native groups on declared public fields and reject group re-exports without leaving partial bindings.
- [x] Reject re-exported bound actions in declared facade fields without rejecting normal cross-module calls.
- [x] Reject bound-action re-exports through a native group's class or instance members.
- [x] Reject live aliases on invocation when their source gains a foreign owner after activation.
- [x] Bind native groups returned by typed Facade properties on access, without eager getter evaluation.
- [x] Bind native method receivers on structural facade implementations without requiring Facade inheritance.
- [x] Isolate startup argument bindings from the action that starts a module and restore the caller's bindings.
- [x] Reject re-exported owned groups in public group fields, including slots, while allowing private storage.
- [x] Reuse the active facade in class-declared method dependencies through cleanup and restore the original provider afterward.
- [x] Verify ownership of annotated slotted facade fields and preservation of a suspended stream cleanup error.
- [x] Surface structural facade ownership binding failures before exposing actions with the wrong settings.
- [x] Verify facade and action-group annotation readers on Python 3.12–3.14 without evaluating unrelated facade annotations or lowering the coverage threshold.
