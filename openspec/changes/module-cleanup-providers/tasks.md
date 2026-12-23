# Tasks

- [x] Keep module providers available during constructor resource cleanup, including failed startup, while restoring the caller's scope and forwarding cleanup exceptions.
- [x] Propagate Boot startup, adapter, and cancellation failures to all module resources and the caller, even when a resource suppresses the failure.

- [x] Reject a startup dependency that completes acquisition after module shutdown and close it in its acquiring task.
