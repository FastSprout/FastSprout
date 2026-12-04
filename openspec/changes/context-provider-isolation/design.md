## Decision

Use one provider type in the existing dependency resolution protocol and context marker. Its return type includes a schema, an awaitable schema, or a synchronous or asynchronous generator yielding a schema. Resource lifetime continues to use the existing dependency scope.

Context configuration errors inherit both FastSproutError and their existing Python exception type. Incompatible values report expected and actual types.
