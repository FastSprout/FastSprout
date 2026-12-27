# 3. Repeated Options

<!-- example-source: examples/interfaces/cli/02_inputs/03_repeated_options.py -->

Collect several values by repeating one option.

Save the source as `03_repeated_options.py`.

```bash
pip install 'fastsprout[cli]'
python 03_repeated_options.py total --quantity 2 --quantity 5
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/02_inputs/03_repeated_options.py"
```

## Result

```text
{"units":7}
```
