## Why

Modular and Boot are usable, but their public documentation does not yet show how independently distributed modules fit together. Readers need a code-first explanation of the facade, package metadata, and monolith startup.

## What Changes

- Document a complete two-module example from facade and settings to package metadata and Boot composition.
- Explain what pip resolves and installs, what Boot discovers and starts, and how consumers import public types.
- Illustrate the difference between package dependencies and runtime calls with graphs.
- Describe automated graph generation and microservice deployment as future capabilities, not current behavior.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

Main documentation navigation, Modular and Boot guides, and references to existing independently installable examples. No runtime API changes.
