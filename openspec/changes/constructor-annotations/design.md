## Decision

For class providers, derive annotation values from the effective call signature instead of the class's field annotations. Match its parameters to the metaclass, `__new__`, or `__init__` callable to resolve postponed types in that callable's namespace. Use the callable's own globals, or combine inherited module namespaces only for generated signatures without a defining callable. Resolve each parameter annotation with `get_type_hints(..., include_extras=True)`. If a name is unavailable, skip that annotation only when the caller supplied the argument or its default explicitly supplies a provider; otherwise preserve the missing-type error.

An explicitly supplied argument also takes precedence over dependency injection, so its unavailable annotation does not prevent construction. Continue validating all other constructor dependencies.

Reuse resolved class parameter annotations within the existing dependency cache while calculating keys and resolving nested providers. Key the cached annotations by the identity of both the callable and the class, together with the supplied parameter names; retain those objects for the lifetime of the cache.

Functions and callable instances keep their existing resolution path. An isolated test suite covers generated Pydantic settings signatures, inherited and decorated constructors, a metaclass call, custom signatures, and both synchronous and asynchronous injection.

Python 3.14 class signatures use the standard forward-reference format so a missing return type does not block construction. Python may evaluate executable annotations while building a signature; this change does not suppress those language-level effects.
