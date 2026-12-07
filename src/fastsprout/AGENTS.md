# Library rules

## Explicit module exports

Every Python module under `src/fastsprout` must define `__all__`, including
package `__init__.py` files. Use an empty list when a module has no exports.
Import public symbols declared in the owning module's `__all__`.

## Protocol names

Name protocols with the suffix `able` so their names distinguish contracts
from implementations. Apply this convention to public and internal protocols;
keep their declarations, exports, imports, and uses consistent.
Reserve the `Base` prefix for base classes; protocol names must not use it.

## Component structure

Before introducing or reorganizing a layer, inspect the closest existing
component and follow its structure. Use `actions/service/datas`, `data/router`,
`data/backend`, and `events/backend` as references for components that expose
contracts and implementations:

```text
component/
    __init__.py
    protocols/
        __init__.py
        ...able.py
    implementation/
        __init__.py
        ...py
```

- Put structural `Protocol` contracts in `protocols/` and concrete behavior in
  `implementation/`. Adding a protocol beside its concrete class in the same
  file does not establish this boundary.
- Implementations depend on protocols. Protocols describe the smallest required
  capability and must not depend on the component's concrete implementations,
  including through `TYPE_CHECKING` imports. Consumers that need a capability
  accept its protocol; consumers that deliberately construct a concrete
  implementation import it through the component's public API.
- Taken together, a layer's protocols must describe its full contract: who
  uses each capability, its types, and its observable behavior. A developer
  should be able to write a compatible implementation from those contracts.
  Keep implementation details in `implementation/` and internal protocols
  out of the public API.
- Export supported contracts and implementations from the component's
  `__init__.py` using explicit `__all__`. Keep internal imports in their owning
  packages so that the public facade does not create circular dependencies.
- Protocols must allow structurally compatible implementations without mandatory
  inheritance. An abstract base class is not a substitute for a structural
  protocol. Reuse existing protocols before introducing a new one.
- Keep responsibility-based files inside these directories. Do not add a nested
  package for each class or split every function into a file. A flat structure
  means avoiding unnecessary nesting within these boundaries; it does not mean
  mixing contracts and implementations to reduce the number of files.
- Mirror implementation and contract tests in the corresponding test packages.
  Keep accepted and rejected typing cases together where they test the same
  public contract. Enforce the dependency direction with import-linter.

This structure makes the extension boundary visible: an adapter or another
layer can depend on a contract while the implementation can be replaced.
Apply it to new components such as `modular` instead of inventing a separate
layout. Simple helpers do not need empty `protocols/` or `implementation/`
directories, and existing unrelated components are not a migration task.

## Layer boundaries and reuse

Follow the dependency direction and module boundaries in `.importlinter`.
Reuse existing contracts and implementations before adding helpers or
abstractions. Keep backend and transport details in their owning layers;
shared contracts must remain usable with other implementations.
Preserve the optional dependency boundaries declared in `pyproject.toml`.
