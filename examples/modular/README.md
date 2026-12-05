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
API. See [module architecture](architecture.md) for the call flow.
