# 2. Service

<!-- example-source: examples/interfaces/cli/01_commands/02_service.py -->

Group commands under a service and complete enum values.

## Source

```{.python}
--8<-- "examples/interfaces/cli/01_commands/02_service.py"
```

## Result

```text

 Usage: 02_service.py [OPTIONS] COMMAND [ARGS]...

 Group commands under a service and complete enum values.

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
