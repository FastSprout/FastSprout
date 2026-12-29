# Console

Use `Console(CLI(), TUI())` to install a single command. Pass
the modules once to `Boot(console, modules=(warehouse,))`.
Boot selects the interface before activating those modules.

| Invocation | Result |
| --- | --- |
| `warehouse` in an interactive terminal | Opens the TUI. |
| `warehouse stock --item pen` | Runs the CLI action once. |
| `warehouse --help` | Lists CLI commands. |
| `warehouse` with redirected input or output | Prints CLI help. |

Create these two files in a new directory. Use a FastSprout build that
includes `Boot.launch()` and the `tui` extra.

## Package the application

### pyproject.toml

```toml
--8<-- "examples/boot/warehouse/pyproject.toml"
```

### src/warehouse/__init__.py

```{.python}
--8<-- "examples/boot/warehouse/src/warehouse/__init__.py"
```

## Build and run

Build the application once. Both commands below use the local wheel.

```bash
uv build --wheel
wheel=./dist/warehouse-0.1.0-py3-none-any.whl
uvx --from "$wheel" warehouse stock --item pen
uvx --from "$wheel" warehouse
```

In the TUI, enter `/stock --item pen`. Both commands show 12 available
pens. Press Ctrl+Q to exit. To keep `warehouse` on your PATH,
install the wheel once.

```bash
uv tool install "$wheel"
warehouse stock --item notebook
warehouse
```

If your FastSprout build is a local wheel, add
`--with /path/to/fastsprout.whl` after `uvx` or `uv tool install`.
Use the full filename of that wheel. Once you publish your application,
replace the path after `--from` with your distribution name and version.
Use `uvx <command>` when the command and distribution share a name.

## Choose a starting point

- [CLI](cli.md) covers typed options, command groups and pipelines.
- [TUI](tui.md) covers forms, action panels and keyboard controls.
- [Pod browser](tui.md#browse-pods-with-vim-keys) combines a read-only table with a command for alerts.
- [Review console](tui.md#build-a-code-review-console) streams findings into the history or a pipe.

## Run a command alongside the API

Save this file as `warehouse_api.py` next to a `pyproject.toml` with
`[project]` version `0.1.0`. The same `stock` action serves CLI and HTTP.
`before_start` reads the region before Gunicorn starts. Boot injects the
module settings into the action.

```{.python}
--8<-- "examples/boot/warehouse_api.py"
```

```bash
pip install 'fastsprout[rest,tui]'
WAREHOUSE_REGION=west fastsprout boot run --application warehouse_api:boot -- stock
```

In another terminal, read the same inventory over HTTP.

```bash
curl http://127.0.0.1:8000/api/warehouse-api/v0/stock
# {"region":"west","available":12}
```

The command runs once in the same worker as the API. Gunicorn keeps serving
after the command returns. Use one worker. A replacement worker starts the
API without repeating the command. If the original worker crashes during the
command, Boot does not retry it.
Pass private module dependencies through `internal=(catalog,)` to keep their
actions out of both interfaces.
