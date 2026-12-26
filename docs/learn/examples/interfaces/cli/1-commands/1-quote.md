# 1. Quote

<!-- example-source: examples/interfaces/cli/01_commands/01_quote.py -->

Calculate a quote with a validated quantity and a choice of currency.

## Source

```{.python}
--8<-- "examples/interfaces/cli/01_commands/01_quote.py"
```

## Result

```text

 Usage: 01_quote.py [OPTIONS] COMMAND [ARGS]...

 Calculate a quote with a validated quantity and a choice of currency.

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
│ quote  Quote the order in the selected currency.                             │
╰──────────────────────────────────────────────────────────────────────────────╯
```
