# Development

```bash
uv sync --locked --extra runtime --group tests --group docs
uv run --no-sync lint-imports
uv run --no-sync ruff check src
uv run --no-sync ruff format --check src
uv run --no-sync basedpyright src
uv run --no-sync pytest
uv build
uv run --no-sync mkdocs serve
```

## Structure

`facade` exports public types, `settings` validates configuration, and
`contracts` defines shared schemas. The quote rules live in `domain`.
`actions/prepare_quote.py` combines them in one `@action` function. Its
parameters name the dependencies and invocation context it needs.

Cross-module imports, including typing imports, use only the provider's
`facade` package. Import-linter checks the selected layer direction and rejects
imports of dependency internals.

## Declaration and activation

`service_b.module:module` declares B's facade and configures its native actions.
The adapter includes B and starts the lifecycle with `await Boot(adapter).run()`.
Boot reads B's installed package requirements and activates A before B.
B resolves A through its public facade and uses its own settings for the quote.

`src/tests/service_b/actions/test_prepare_quote.py` checks calls from B to A,
including separate requests and shutdown. Use
`help(ServiceBFacade)` or `ServiceBFacade.__help__()` to inspect the API.

## Documentation

This project opts in to documentation with the `docs` dependency group.
`mkdocs build` and `mkdocs serve` call `pydantic-settings-export` through the
`fastsprout-settings` plugin. The exporter owns `docs/configuration.md` and
`.env.example`; edit settings descriptions instead of those generated files.
No service activation is needed to build the documentation.

## CI and hooks

GitLab and GitHub run lint/import checks, a Python test/type matrix and package
validation. Commit `uv.lock`; CI uses `--locked`. Boot initializes Git and
installs hooks automatically. Existing repositories use native prek workspace
discovery, so adding a module requires no manual hook installation.

## Pricing and quote use cases

A's `pricing.calculate` action validates the quantity and calculates a total using
its own `unit_price` and `max_quantity` settings. B's `prepare_quote` action obtains
that price through A's public facade, then applies B's budget/maximum-total rule.
Domain functions receive values and remain independent of settings or DI.
