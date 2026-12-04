## Decision

Use an internal DependencyTypeError inheriting FastSproutError and TypeError. Reuse it for invalid dependency providers and asynchronous providers rejected by synchronous resolution; keep their messages and existing coroutine cleanup.
