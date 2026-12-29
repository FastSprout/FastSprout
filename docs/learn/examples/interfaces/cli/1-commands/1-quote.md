# 1. Quote

<!-- example-source: examples/interfaces/cli/01_commands/01_quote.py -->

Calculate a quote with a validated quantity and a choice of currency.

Save the source as `01_quote.py`.

```bash
pip install 'fastsprout[cli]'
python 01_quote.py quote --item-count 2
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/01_commands/01_quote.py"
```

## Result

```text
{"total":24,"currency":"PLN"}
```
