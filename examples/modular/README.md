# Modular example

Two independently packaged business modules form the example:

| Project | Distribution | Import package | Role |
| --- | --- | --- | --- |
| [Service A](module_service_a/README.md) | `fastsprout-example-service-a` | `service_a` | Provides an operation through its public facade. |
| [Service B](module_service_b/README.md) | `fastsprout-example-service-b` | `service_b` | Consumes Service A through that facade. |

A calculates prices. B applies its own budget policy using A's public
facade, which it receives through `Depends`. Each project is an independent
package with settings, pytest tests and import-linter contracts.

```bash
cd examples/modular/module_service_b
uv sync --locked --extra runtime --group tests
uv run --no-sync lint-imports
uv run --no-sync basedpyright src
uv run --no-sync pytest
```

## Run one module

From `examples/modular`, run either package with its own optional Boot declaration.

```bash
uv run --directory module_service_a --locked --extra standalone service-a pricing --quantity 3
uv run --directory module_service_b --locked --extra standalone service-b prepare-quote --quantity 3 --budget 100
```

Both commands return a total of 37.50 with default settings. B requires A's
installed package. Boot loads A in the same process and exposes only B's
commands. Omit the arguments after the command name to open the TUI.

## Run the monolith

Run the monolith from the Service B directory:

```bash
uv run --no-sync python ../../boot/local.py
```

The example selects only B. Boot starts A from the installed dependencies and
the adapter prints a quote using both modules.

The [quote tests](module_service_b/src/tests/service_b/actions/test_prepare_quote.py)
run B through Boot. Boot uses installed entry points and B's package metadata
to activate A. The tests verify separate settings, shared context within a
request, isolation across concurrent calls, and cleanup.

Use `help(ServiceBFacade)` or `ServiceBFacade.__help__()` to inspect the public
API. See the [Modular guide](../../docs/guide/modular.md) for the package
metadata and startup, and [module architecture](architecture.md) for the call
flow.

## Development tools

Run project commands from the relevant module directory. Service B's
[development guide](module_service_b/docs/development.md) covers import checks
and the optional documentation build.

Boot initializes Git and installs hooks automatically when generating a module.
It reuses an enclosing repository and its native prek workspace rather than
creating a nested repository. Each module's hook configuration remains local to
that project; no manual installation is needed when adding another module.

Dependency graphs are planned. Documentation generation is optional. The module
project generator belongs to `boot`; see [generation options](../boot/README.md).
