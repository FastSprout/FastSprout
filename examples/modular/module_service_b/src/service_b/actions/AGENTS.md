# Action rules

Implement each use case as a named FastSprout action function with task-specific
dependencies. Group files by responsibility. Add a `Service` for a reusable
capability. Resolve dependencies through `Depends` and invocation values
through `Context`. Reuse domain rules and typed contracts.

Consume other modules through their facade exports. Keep transport selection,
module activation and resource startup in framework bootstrap. Add no forwarding
action or service merely to pass arguments to another method.
