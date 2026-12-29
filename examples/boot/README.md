# Boot: generate a module

The Typer CLI belongs to `fastsprout.boot`:

```bash
uv run --extra boot fastsprout boot new orders \
  --destination /tmp/module_orders \
  --distribution acme-orders \
  --python '>=3.13,<3.15' \
  --fastsprout-source .

uv run --extra boot fastsprout boot new billing \
  --destination /tmp/module_billing \
  --distribution acme-billing \
  --python '>=3.13,<3.15' \
  --layer data-sql --layer events-nats \
  --module 'orders.facade:OrdersFacade=acme-orders>=0.1.0,<1' \
  --module-source acme-orders=/tmp/module_orders \
  --runtime-dependency 'httpx>=0.28,<1' \
  --fastsprout-source . \
  --docs
```

Local source options are explicit development overrides for unpublished
packages. Omit them to use the normal configured package index. Module
requirements are ordinary package requirements. The host explicitly installs
each selected provider’s `[runtime]` extra; the consumer does not select an
implementation. Pip checks version constraints.

`--python` accepts a minor version or a range, intersects it with FastSprout's
compatibility metadata and derives `.python-version` and both CI matrices.
Incompatible ranges fail before creating files. Repeated `--layer` options
select FastSprout extras and the internal layout together. Core and modular are
always included; the default adds actions. SQL includes data and actions;
broker integrations include events and actions.

The bundled Copier template provides validated pricing settings, public
schemas, and a typed facade. The native `calculate_price` action uses the
module's unit price and quantity limit. `module.py` declares the facade and
supplies the action through the module injector.

Boot initializes Git and installs hooks by default. Inside an existing Git
repository it reuses that repository and installs the native workspace hook at
the root. Use `--no-git` only when explicitly skipping both steps.

The project also includes tests, import rules, hooks, both CI providers and
`uv.lock`. Resolution failures keep the project and report the solver's error.
Use `--no-lock` only when intentionally preparing an unresolved scaffold.
Existing destinations are rejected. Boot uses Ruff to format rendered Python.

Check the consumer:

```bash
cd /tmp/module_billing
uv sync --locked --extra runtime --group tests
uv run --no-sync lint-imports
uv run --no-sync basedpyright src
uv run --no-sync pytest
uv build
```

Both CI providers check lint/import boundaries once, then tests and typing on
each selected Python version. They retain test reports, coverage and built
packages. They run on merge/pull requests and skip validated development-to-main
merges and tags. Package publishing is not configured.

`--standalone` adds a package-local `boot.py` and a console script. To try it,
generate a module with the flag and run its pricing command.

```bash
uv run --extra boot fastsprout boot new inventory --standalone --fastsprout-source .
uv run --directory inventory --locked --extra standalone inventory calculate-price --quantity 3
```

The `standalone` extra installs the module's runtime requirements and terminal
support. Omit the arguments after `inventory` to open the TUI.

`--docs` adds Material assets, API and development pages, and an optional docs
group. The configured MkDocs plugin invokes `pydantic-settings-export` to create
`docs/configuration.md` and `.env.example`; the template never writes them.

```bash
uv sync --locked --extra runtime --group docs
uv run --no-sync mkdocs serve
uv run --no-sync mkdocs build --strict
```

Docs CI is opt-in: `BUILD_DOCS=1` in GitLab or repository variable
`BUILD_DOCS=true` in GitHub. Hooks are already installed by boot; native prek
workspaces discover nested module configurations automatically.

The checked-in [modular example](../modular/README.md) shows the default structure
and two explicitly connected public facades.

## Runtime composition

Run one module directly from the repository root, without an adapter:

```bash
uv run --extra modular python examples/boot/single_module.py
```

For a service containing another action group, run:

```bash
uv run --extra modular python examples/boot/nested_groups.py
```

The adapter selects the modules it exposes. Boot starts their dependencies
from installed package metadata before running the adapter.

```python
from fastsprout.boot import Adapterable, Boot
from orders.module import module


async def run(adapter: Adapterable) -> None:
    adapter.include(module)
    await Boot(adapter).run()
```

Inside `__call__`, the adapter uses `host.get(OrdersFacade)` and calls
`await facade.calculate_price(PriceRequestSchema(quantity=3))`. Each Boot run creates
a host and closes the modules when its adapters finish.

Installed modules expose lightweight facade entry points in `fastsprout.modules`
and local declarations in `fastsprout.implementations`. Consumers import the
public facade and contracts from `orders.facade`.

## Select a mode from the CLI

Declare named `Boot` instances in Python as shown in [modes.py](modes.py).
Each adapter includes the modules it exposes. Boot starts their dependencies
and shares module activation across the adapters in the selected mode.

```bash
fastsprout boot run --application examples.boot.modes:modes --mode console
```

The options can also be supplied through `FASTSPROUT_BOOT_APPLICATION` and
`FASTSPROUT_BOOT_MODE`. Module settings stay with each module declaration.

For the installed A/B example, generate a combined configuration reference:

```bash
uv run --extra boot --extra docs fastsprout boot settings \
  --application examples.boot.local:boot
```

The command replaces `.env.example` and `docs/generated/configuration.md` in the
current directory. It includes the settings for B and its dependency A without
starting either module. Runtime values are not copied; default factories are
shown as computed values rather than executed.

## Serve a module over HTTP

Run [rest.py](rest.py) with Boot and Gunicorn from the repository root:

```bash
uv run --extra rest fastsprout boot run --application examples.boot.rest:boot
```

Set `FASTSPROUT_REST_BIND` and `FASTSPROUT_REST_WORKERS` to configure the
server. `REST(configure=...)` configures the native FastAPI application in
each worker. `Network(api, before_start=...)` runs an optional synchronous
callback once before Gunicorn starts its workers.

See the [REST examples](../interfaces/rest/README.md) for request and response examples.

## Run a command once and keep the API running

[warehouse_api.py](warehouse_api.py) exposes one stock check through CLI and
REST. Run the server, then use a second terminal for the HTTP request.

```bash
WAREHOUSE_REGION=west uv run --extra rest --extra tui fastsprout boot run --application examples.boot.warehouse_api:boot -- stock
curl http://127.0.0.1:8000/api/warehouse-api/v0/stock
```

Both return the stock level of 12 for region `west`. Replacing the Gunicorn
worker keeps the API available without repeating the startup command.

## Use the same action from MCP, REST and Events

[catalog.py](catalog.py) exposes one quote calculation through three interfaces.

```bash
UNIT_PRICE=18 uv run --extra rest --extra events --extra mcp fastsprout boot run --application examples.boot.catalog:boot
```

Connect to `http://127.0.0.1:8000/mcp/` and call `catalog.quote` with
`{"request":{"quantity":2}}`. Expect `{"total":36}`.

For a subprocess client, [prices.py](prices.py) exposes a tool over stdio.
Configure the client to run `fastsprout boot run --application examples.boot.prices:boot`
from the repository root. Call `prices.quote` with the same arguments.

## Publish from HTTP or CLI

[messaging.py](messaging.py) accepts an order over HTTP. Send the request
from a second terminal and look for `Ordered 3 items` in the worker log.

```bash
uv run --extra rest --extra events fastsprout boot run --application examples.boot.messaging:boot
curl -H 'Content-Type: application/json' -d '{"quantity":3}' http://127.0.0.1:8000/api/messaging/v0/submit
```

[dispatch.py](dispatch.py) sends an order through two local queues.
The second queue prints `Receipt for order 42` before the command exits.

```bash
uv run --extra tui --extra events python examples/boot/dispatch.py submit --order-id 42
```

## Run CLI and TUI with one command

From the repository root, build the local framework and the
[warehouse application](warehouse/src/warehouse/__init__.py). The application
wheel declares one command in [pyproject.toml](warehouse/pyproject.toml).
Use the local framework wheel until the terminal interfaces are published.

```bash
uv build --wheel --out-dir dist/warehouse
uv build --wheel examples/boot/warehouse --out-dir dist/warehouse
uvx --with ./dist/warehouse/fastsprout-*.whl --from ./dist/warehouse/warehouse-*.whl warehouse stock --item pen
uvx --with ./dist/warehouse/fastsprout-*.whl --from ./dist/warehouse/warehouse-*.whl warehouse
```

Enter `/stock --item pen` in the TUI. Press Ctrl+Q to exit.
Install the command on your PATH to use either mode.

```bash
uv tool install --with ./dist/warehouse/fastsprout-*.whl ./dist/warehouse/warehouse-*.whl
warehouse stock --item notebook
warehouse
```
