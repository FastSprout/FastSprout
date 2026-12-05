# ServiceB

Distribution: `fastsprout-example-service-b`. Import package: `service_b`.
Python: `<3.15,>=3.12` (CI: 3.12, 3.13, 3.14).
FastSprout layers: core, actions, modular.

```bash
uv sync --locked --extra runtime --group tests
uv run --no-sync python -c 'from service_b.facade import ServiceBFacade; help(ServiceBFacade)'
uv run --no-sync lint-imports
uv run --no-sync ruff check src
uv run --no-sync ruff format --check src
uv run --no-sync basedpyright src
uv run --no-sync pytest
uv build
```

`ServiceBSettings` reads `SERVICE_B_MAX_TOTAL`. Import it and the quote schemas
from `facade`.

`actions/prepare_quote.py` calls A through its facade and applies B's budget
and maximum total. `module.py` supplies the native action through DI.
The adapter includes B and `await Boot(adapter).run()` discovers A from B's
package metadata. See the [quote tests](src/tests/service_b/actions/test_prepare_quote.py)
for the working flow and its settings and context checks.

Use `QuoteRejected.reason` in a caller that handles quote rejections by reason.
A caller can construct `QuotePrepared.from_quote(quote)` from an accepted quote and
publish it through its configured event bus.

Base installation exposes the facade and contracts. Install `[runtime]` for
implementation dependencies. Other modules consume only public facade exports,
including typing imports; import-linter enforces these boundaries.

## Module dependencies

- `fastsprout-example-service-a<1,>=0.1.0`: `service_a.facade:ServiceAFacade`; bootstrap supplies `service_a`.

The host installs each selected provider’s `[runtime]` extra explicitly. A
consumer depends on public contracts without choosing the provider implementation.

## Local development sources

Explicit `tool.uv.sources` overrides are enabled for:
- `fastsprout` at `../../..`.
- `fastsprout-example-service-a` at `../module_service_a`.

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
