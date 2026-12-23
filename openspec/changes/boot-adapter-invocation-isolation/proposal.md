# Proposal

Isolate adapter invocations from an unrelated dependency scope when Boot is started inside an existing action. This is the first part of modular-boot task 3.4.

## Capabilities

### New Capabilities
- `boot-adapter-invocation-isolation`: Start adapter tasks without inheriting their caller's invocation state.

### Modified Capabilities
None.
