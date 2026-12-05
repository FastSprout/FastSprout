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

`actions/pricing.py` groups pricing operations. `module.py` supplies that
group to the facade through DI.
`Module(ServiceAFacade, settings, configure=configure)` accepts explicit
settings for local use and testing.

Base installation exposes the facade and contracts. Install `[runtime]` for
implementation dependencies. Other modules consume only public facade exports,
including typing imports; import-linter enforces these boundaries.

Import `calculate_total` from `service_a.facade` to calculate a total using an
explicit unit price and quantity limit. The facade's `pricing.calculate`
operation applies A's configured pricing policy.

## Local development sources

Explicit `tool.uv.sources` overrides are enabled for:
- `fastsprout` at `../../..`.

Keep these paths available when using uv in the repository. Independent wheel
installs do not use these overrides. Package requirements remain ordinary
index dependencies for downstream consumers.

## CI

The bundled GitLab and GitHub files are examples for the module's own
repository root. Before running them in a standalone checkout, publish the
dependencies to the configured package index, remove the local source overrides
above, and regenerate `uv.lock`.

CI validates pull and merge requests into `development` or `main`, except
`development` → `main` within the same repository. Pushes and release tags do not start these checks.
It runs lint once, tests and typing on Python 3.12–3.14, then builds a wheel and
source archive. It does not publish either artifact.
