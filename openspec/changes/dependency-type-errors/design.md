## Decision

Use an internal DependencyTypeError inheriting FastSproutError and TypeError. Reuse it for invalid dependency providers, asynchronous providers rejected by synchronous resolution, and invalid chunk replacement targets; keep their messages and existing coroutine cleanup.
