# CLI Examples

Run a command with Pydantic validation and shell completion.
```bash
uv run --extra cli python examples/interfaces/cli/01_commands/01_quote.py quote --item-count 2
```

## 1. Commands

| File | Shows |
| --- | --- |
| [01_commands/01_quote.py](01_commands/01_quote.py) | Calculate a quote with a validated quantity and a choice of currency. |
| [01_commands/02_service.py](01_commands/02_service.py) | Group commands under a service and complete enum values. |
