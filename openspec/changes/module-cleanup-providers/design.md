# Design

Each facade activation owns a resource stack. Its parent stack closes it under the module's provider scope, with unrelated invocation state detached. The closing scope restores its caller and forwards exception information and suppression results to preserve resource cleanup and rollback semantics.

Action ownership after startup remains in modular-boot tasks 3.4 and 3.6.
