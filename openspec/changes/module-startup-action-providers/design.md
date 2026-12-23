# Design

During facade construction, native actions resolve providers from the module injector before falling back to the existing global injector. The task-local scope does not modify action instances, so slotted groups work. Explicit independent injectors keep their own configuration.

A child task may retain the construction context while the module is active; after cleanup or failed startup, resolving a native action through that context fails. Boot detaches its adapter tasks from a surrounding construction scope and restores it afterward.

Ownership of actions called after construction and saved-handle protection remain in modular-boot tasks 3.4 and 3.6.
