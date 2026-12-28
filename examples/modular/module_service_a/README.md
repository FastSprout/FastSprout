# ServiceA

Distribution: `fastsprout-example-service-a`. Import package: `service_a`.
Python: `<3.15,>=3.12` (CI: 3.12, 3.13, 3.14).
FastSprout layers: core, actions, modular.

```bash
uv sync --locked --extra runtime --group tests
uv run --no-sync python -c 'from service_a.facade import ServiceAFacade; help(ServiceAFacade)'
uv run --no-sync lint-imports
uv run --no-sync ruff check src
uv run --no-sync ruff format --check src
uv run --no-sync basedpyright src
uv run --no-sync pytest
uv build
```

`ServiceASettings` reads `SERVICE_A_UNIT_PRICE` and
`SERVICE_A_MAX_QUANTITY`. Import it and the pricing schemas from `facade`.

`actions/pricing_service.py` groups pricing operations. `module.py` supplies that
group to the facade through DI.
`Module(ServiceAFacade, settings, configure=configure)` accepts explicit
settings for local use and testing.

Base installation exposes the facade and contracts. Install `[runtime]` for
implementation dependencies. Other modules consume only public facade exports,
including typing imports; import-linter enforces these boundaries.

Import `calculate_total` from `service_a.facade` to calculate a total using an
explicit unit price and quantity limit. The facade's `pricing.calculate`
operation applies A's configured pricing policy.

## Run this package on its own

```bash
uv run --locked --extra standalone service-a pricing --quantity 3
```

With no arguments in an interactive terminal, `service-a` opens the TUI.
The command loads `service_a.boot:boot`. A monolith imports
`service_a.module:module` and chooses its own interfaces.

## Hooks and CI

Boot initializes Git and installs the standard prek hooks automatically.
Inside an existing repository, it reuses that repository and installs hooks at
its root so native workspace discovery covers the module. No manual hook
installation is needed. Commit the generated `uv.lock`; hooks use each project's
uv environment. Use `--no-git` only to explicitly skip Git and hook setup.

Both CI providers check merge/pull requests. Lint and import checks run once;
tests and typing run on each supported Python version; wheel and sdist are built
and validated as artifacts. Already validated development-to-main merges and
release tags do not repeat these checks. Neither pipeline publishes packages.

## Local development sources

Explicit `tool.uv.sources` overrides are enabled for:
- `fastsprout` at `../../..`.

Keep these paths available in CI or remove the overrides after publishing the
required packages to the configured index. Package requirements remain ordinary
index dependencies for downstream consumers.
