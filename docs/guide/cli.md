# CLI

Use `@cli` to turn a typed action into a shell command. FastSprout derives
options from its request schema, resolves dependencies and sends the result
to stdout. Choose [TUI](tui.md) for a full-screen application or
[Console](console.md) to ship both modes under one command.

## Run your first command

Install the CLI extra and save the following file as `01_quote.py`.

```bash
pip install 'fastsprout[cli]'
```

```{.python}
--8<-- "examples/interfaces/cli/01_commands/01_quote.py"
```

```console
$ python 01_quote.py --output json quote --item-count 2
{"total":24,"currency":"PLN"}
$ python 01_quote.py --output json quote --item-count 2 --currency EUR
{"total":6,"currency":"EUR"}
$ python 01_quote.py quote --item-count 0
Error: --item-count: Input should be greater than 0
```

The function name becomes the command. The field `item_count` becomes
`--item-count`. Pydantic rejects zero before `quote` runs. The process
writes the error to stderr and exits with status 2. Run
`python 01_quote.py quote --help` to inspect the available options.

## Choose a command shape

Each example includes the complete source, a command to run and the captured
output. Save each file under the name shown on its page.

| Start with | What to try |
| --- | --- |
| [No input](../learn/examples/interfaces/cli/1-commands/3-health.md) | Run `health` without a request schema. |
| [One request](../learn/examples/interfaces/cli/1-commands/1-quote.md) | Choose a currency and validate a positive quantity. |
| [A service](../learn/examples/interfaces/cli/1-commands/2-service.md) | Compare `stock count --region north`, `stock by-region` and `stock total`. |

Put `@cli` on a service and `@action` on each method you want to expose.
`StockService.by_region` becomes `stock by-region`. With a single action,
the service name alone identifies the command. Each path must be unique
across the selected modules.

## Parse inputs

| Example | Input | What the action receives |
| --- | --- | --- |
| [Flags](../learn/examples/interfaces/cli/2-inputs/1-flags.md) | `--no-notify` | `False` instead of the default `True`. |
| [Nested values](../learn/examples/interfaces/cli/2-inputs/2-nested-values.md) | `--address '{"city":"Gdansk"}'` | An address model. Omission keeps the default. Explicit `null` clears it. |
| [Repeated options](../learn/examples/interfaces/cli/2-inputs/3-repeated-options.md) | `--quantity 2 --quantity 5` | The list `[2, 5]`. |
| [Identifiers](../learn/examples/interfaces/cli/2-inputs/4-identifiers.md) | `--key 12` or `--key '"12"'` | An integer or a string for the same union field. |

A boolean field reserves both flag names. Declaring `notify` and `no_notify`
in one request would give two fields the flag `--no-notify`. FastSprout
reports the conflict when it builds the command.

## Supply dependencies

A caller provides a name or quantity. The application provides the greeting
or unit price. Neither service needs an extra option for that dependency.

- [Inject a provider](../learn/examples/interfaces/cli/3-dependencies/1-provider.md) with `prefix = Depends(salutation)`. Inspect `greeting --help` to see which fields the caller controls.
- [Read module settings](../learn/examples/interfaces/cli/3-dependencies/2-settings.md) with `settings: PriceSettings = Depends()`. Change the configured price and rerun `pricing --quantity 3`.

## Send results to a terminal or pipeline

A terminal displays Rich tables. A pipe or file receives JSON. Place
`--output` before the command to override the automatic selection.

| Result | Terminal | Pipeline |
| --- | --- | --- |
| One schema | One row | One JSON object |
| [List of schemas](../learn/examples/interfaces/cli/4-output/2-table.md) | One table | One JSON array |
| [Async iterator](../learn/examples/interfaces/cli/4-output/1-stream.md) | Each result as it arrives | One JSON value per line |
| `None` | No output | No output |

```bash
python 02_table.py --output rich report
python 02_table.py report > jobs.json
python 01_stream.py batches --units 7 > batches.jsonl
```

## Pipe results between commands

Save the [batch example](../learn/examples/interfaces/cli/4-output/1-stream.md)
as `01_stream.py`. Bash sends stdout to the file or pipe you choose. FastSprout
writes one JSON object per batch when stdout leaves the terminal.

| Bash | Effect |
| --- | --- |
| `> file` | Create the file or replace its contents. |
| `>> file` | Append to the file, creating it if needed. |
| `a \| b` | Send stdout from `a` to stdin of `b`. |
| `tee file` | Replace the file and pass the same bytes to stdout. |
| `tee -a file` | Append to the file and pass the same bytes to stdout. |

Save this script as `03_pipeline.sh` beside `01_stream.py`. Run
`bash 03_pipeline.sh`. Each run uses a fresh temporary directory.

```bash
--8<-- "examples/interfaces/cli/04_output/03_pipeline.sh"
```

The first command writes one batch to the history. The second appends two.
The last pipeline prints three batches, saves them in `latest.jsonl` and
appends them to `history.jsonl`. The two files now contain three and six
lines respectively.

```jsonl
{"start":1,"end":3}
{"start":4,"end":6}
{"start":7,"end":7}
```

Use a pipe alone to count batches without saving the output.

```bash
python 01_stream.py batches --units 7 | wc -l
```

Redirect stderr separately with `2>` to keep errors out of the JSON stream.
Bash opens a file named after `>` before it starts the command, even when
validation fails. With `pipefail`, `bash 03_pipeline.sh 0` exits with status 2.

## Inspect help and enable completion

For Python help, save the quote example as `shop.py` and run the following
from the same directory.

```python
from shop import terminal

help(terminal)
print(terminal.__help__())
```

`Module.from_namespace(__name__)` reads the loaded module's `__help__()`
or docstring. A module with a public facade delegates to that facade.

Give the application its own command in your project's `pyproject.toml`.

```toml
[project.scripts]
shop = "shop:boot.launch"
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

Follow [Console](console.md) to build a wheel and run it through `uvx`.
In an existing event loop, pass arguments to `CLI(args=...)` and call
`await boot.run()`. Use `boot.launch()` for a synchronous entry point.
