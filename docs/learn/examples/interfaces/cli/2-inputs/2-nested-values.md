# 2. Nested Values

<!-- example-source: examples/interfaces/cli/02_inputs/02_nested_values.py -->

Pass a nested address and a mapping as JSON.

A missing address keeps the default depot. Pass `--address null` for pickup.

Save the source as `02_nested_values.py`.

```bash
pip install 'fastsprout[cli]'
python 02_nested_values.py ship --address '{"city":"Gdansk"}' --labels '{"speed":"express"}'
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/02_inputs/02_nested_values.py"
```

## Result

```text
{"destination":"Gdansk","speed":"express"}
```
