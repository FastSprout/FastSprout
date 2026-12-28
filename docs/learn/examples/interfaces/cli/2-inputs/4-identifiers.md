# 4. Identifiers

<!-- example-source: examples/interfaces/cli/02_inputs/04_identifiers.py -->

Distinguish a numeric key from a text code.

Compare `--key 12` with `--key '"12"'`. The inner quotes preserve a JSON string.

Save the source as `04_identifiers.py`.

```bash
pip install 'fastsprout[cli]'
python 04_identifiers.py lookup --key '"12"'
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/02_inputs/04_identifiers.py"
```

## Result

```text
{"field":"code","value":"12"}
```
