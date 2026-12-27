# 1. Stock

<!-- example-source: examples/interfaces/tui/01_commands/01_stock.py -->

Browse stock commands and validate a replenishment request.

Save as `warehouse.py`. Run `fastsprout boot run --application warehouse:boot`
to open the interactive view. Use `python warehouse.py stock levels` for the
same service in the CLI.

## Source

```{.python}
--8<-- "examples/interfaces/tui/01_commands/01_stock.py"
```

## Result

```text

 Usage: 01_stock.py [OPTIONS] COMMAND [ARGS]...

 Browse stock commands and validate a replenishment request.

 Save as `warehouse.py`. Run `fastsprout boot run --application warehouse:boot`
 to open the interactive view. Use `python warehouse.py stock levels` for the
 same service in the CLI.

╭─ Options ────────────────────────────────────────────────────────────────────╮
│ --output                    <json|rich>  Rich in a terminal, JSON when       │
│                                          redirected.                         │
│ --install-completion        <bool>       Install completion for the current  │
│                                          shell.                              │
│ --show-completion           <bool>       Show completion for the current     │
│                                          shell, to copy it or customize the  │
│                                          installation.                       │
│ --help                      <bool>       Show this message and exit.         │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ stock                                                                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```
