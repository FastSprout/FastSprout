# Design

Each entry uses a fresh injector, startup cache and resource stack. A task-local stack pairs nested entries with their exits. Constructor injection is local to startup.

Call-time action injection, saved handle invalidation and host composition are separate increments. Code using a facade must keep its use within the context.
