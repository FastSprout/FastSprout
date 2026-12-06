# Modular and Boot reference

[Modular](../api/modular.md) defines a module and its public facade. Consumers
import the facade and its exported types, not the provider's implementation.

[Boot](../api/boot.md) runs adapters over active modules. Each adapter selects
modules with `include(*modules)` and obtains an active facade with
`host.get(FacadeClass)`.

## Installed packages

Pip resolves the requirements in each distribution's `pyproject.toml`.
Boot uses the installed metadata to find module dependencies and these entry points.

| Entry-point group | Target |
| --- | --- |
| `fastsprout.modules` | Public facade class |
| `fastsprout.implementations` | Local module declaration |

Follow the [Modular guide](../guide/modular.md) for the package metadata and
dependency graphs, or [run the monolith](../learn/examples/modular/index.md).
