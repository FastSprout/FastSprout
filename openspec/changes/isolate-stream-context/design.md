# Design

Keep one asyncio task for each active stream. Each read requests one step, with
no prefetch. The worker opens, resumes, and closes the generator in the same
task so task-bound resources can be released correctly.

The worker uses a separate invocation cache and resource scope. Copy resolved
request context values, but not values resolved through a yield dependency,
including dependencies reached through a cached provider. A stream that needs
such a value resolves its own provider.
