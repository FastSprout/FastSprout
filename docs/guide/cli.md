# CLI

Use `@cli` to run a FastSprout action from a terminal. The action takes the
same request model as a Python call. Typer builds the command and its options.
Pydantic validates the request before the action runs.

## Run a command

Install `pip install 'fastsprout[cli]'` and save this file as `shop.py`.

```{.python}
--8<-- "examples/interfaces/cli/01_commands/01_quote.py"
```

```console
$ python shop.py --output json quote --item-count 2
{"total":24,"currency":"PLN"}
$ python shop.py --output json quote --item-count 2 --currency EUR
{"total":6,"currency":"EUR"}
$ python shop.py quote --item-count 0
Error: --item-count: Input should be greater than 0
```

`item_count` becomes `--item-count`. Omit an optional field to use its model
default or default factory. Pass a nested model as JSON, for example
`--address '{"number":9}'`. Use `quote --help` to see required options,
field descriptions and choices. Dependencies stay inside the action.

Pass mappings as JSON, for example `--metadata '{"key":"value"}'`. For a nullable
nested model, `--address null` clears the value. Omitting `--address` keeps
the model default. For `str | int`, `--value 12` gives an integer and
`--value '"12"'` preserves the digits as a string.

A boolean field named `notify` provides `--notify` and `--no-notify`.
Declaring `no_notify` in the same model would reuse the second flag, so
FastSprout reports both field names when it builds the command.

Boot can also load the same declaration from the directory containing `shop.py`.

```bash
fastsprout boot run --application shop:boot -- quote --item-count 2
```

## Read help from Python

Inspect the selected modules before starting Boot. Python's `help()` prints
the public documentation. FastSprout's `__help__()` returns it as text.

```{.python}
from shop import terminal

help(terminal)
print(terminal.__help__())
```

With `Module(CatalogFacade)`, the module delegates to
`CatalogFacade.__help__()`. Use `help(CatalogFacade)` to inspect the Python
class directly. With `Module.from_namespace(__name__)`, FastSprout reads the
loaded module's `__help__()` or its docstring. It does not import a missing
module to read help.

`shop --help` shows the selected documentation above the command list.
`shop quote --help` shows the action description and request options.

## Enable tab completion

Give the application its own command in your project's `pyproject.toml`.

```toml
[project.scripts]
shop = "shop:main"
```

Install the project with `pip install -e .` and run `shop --install-completion`.
Open a new shell. Use `shop --show-completion` to inspect the script.

| Type before pressing Tab | Completion |
| --- | --- |
| `shop qu` | `quote` |
| `shop quote --it` | `--item-count` |
| `shop quote --currency E` | `EUR` |

Completion reads command metadata without invoking the action. Both
`Literal` choices and string enum values come from the request model.

## Group commands

Put `@cli` on a service to include its actions. The
[stock example](../learn/examples/interfaces/cli/1-commands/2-service.md)
defines `stock count --region north`, `stock by-region` and `stock total`. A service with one
action uses just the service name. Command paths must be unique across
the selected modules.

## Output and errors

A terminal displays Rich tables. Redirecting output to a file or piping it
to another command selects JSON. Use `--output json` or `--output rich`
before the command to override the automatic choice.

The stock example returns a list of models. Each model contributes one row
to a single table. Missing fields leave blank cells. An empty list prints `[]`.

```console
$ python 02_service.py stock by-region
┏━━━━━━━━┳━━━━━━━━━━━┓
┃ Region ┃ Available ┃
┡━━━━━━━━╇━━━━━━━━━━━┩
│ north  │ 5         │
│ south  │ 8         │
└────────┴───────────┘
$ python 02_service.py stock by-region | cat
[{"region":"north","available":5},{"region":"south","available":8}]
```

Async streams print each item as it arrives, one JSON value per line or
one Rich rendering per item. An action returning `None` prints nothing.
The console entry point
exits with code 2 for invalid input. Action failures propagate after cleanup.

Use `launch(boot)` at a console entry point. In an existing async application,
use `await boot.run()` and supply arguments with `Cli(args=["quote",
"--item-count", "2"])`.
