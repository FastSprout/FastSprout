# CLI Examples

Run a command with Pydantic validation and shell completion.
```bash
uv run --extra cli python examples/interfaces/cli/01_commands/01_quote.py quote --item-count 2
```

[Redirect output with `>`, `>>`, `|` and `tee`](04_output/03_pipeline.sh) with Bash:

```bash
uv run --extra cli bash examples/interfaces/cli/04_output/03_pipeline.sh 7
```

## 1. Commands

| File | Shows |
| --- | --- |
| [01_commands/01_quote.py](01_commands/01_quote.py) | Calculate a quote with a validated quantity and a choice of currency. |
| [01_commands/02_service.py](01_commands/02_service.py) | Group commands under a service and complete enum values. |
| [01_commands/03_health.py](01_commands/03_health.py) | Expose a command without request parameters. |

## 2. Inputs

| File | Shows |
| --- | --- |
| [02_inputs/01_flags.py](02_inputs/01_flags.py) | Turn a boolean default off with a negative flag. |
| [02_inputs/02_nested_values.py](02_inputs/02_nested_values.py) | Pass a nested address and a mapping as JSON. |
| [02_inputs/03_repeated_options.py](02_inputs/03_repeated_options.py) | Collect several values by repeating one option. |
| [02_inputs/04_identifiers.py](02_inputs/04_identifiers.py) | Distinguish a numeric key from a text code. |

## 3. Dependencies

| File | Shows |
| --- | --- |
| [03_dependencies/01_provider.py](03_dependencies/01_provider.py) | Inject a service dependency without adding a command option. |
| [03_dependencies/02_settings.py](03_dependencies/02_settings.py) | Read business settings from the active module. |

## 4. Output

| File | Shows |
| --- | --- |
| [04_output/01_stream.py](04_output/01_stream.py) | Emit one JSON object per batch. |
| [04_output/02_table.py](04_output/02_table.py) | Render a list of typed results as one Rich table. |
