# Modular and Boot reference

Declare modules and their public facades with [Modular](../api/modular.md).
An adapter picks modules with `include(*modules)`. After [Boot](../api/boot.md)
starts them, the adapter can call `host.get(FacadeClass)` to obtain a facade.

## Installed packages

Pip resolves the requirements in each distribution's `pyproject.toml`.
Boot reads the installed metadata for dependencies and these entry points:

| Entry-point group | Target |
| --- | --- |
| `fastsprout.modules` | Public facade class |
| `fastsprout.implementations` | Local module declaration |

Follow the [Modular guide](../guide/modular.md) for the package metadata and
dependency graphs, or [run the monolith](../learn/examples/modular/index.md).
