# 1. Stock

<!-- example-source: examples/interfaces/tui/01_commands/01_stock.py -->

Browse stock commands and validate a replenishment request.

Run `fastsprout boot run --application warehouse:boot`
to open the interactive view. Use `python warehouse.py stock levels` for the
same service in the CLI.

Save the source as `warehouse.py`.

```bash
python warehouse.py stock forecast --quantity 3 --region South
```

## Source

```{.python}
--8<-- "examples/interfaces/tui/01_commands/01_stock.py"
```

## Result

```text
{"region":"South","available":11}
```
