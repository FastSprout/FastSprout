# 2. Table

<!-- example-source: examples/interfaces/cli/04_output/02_table.py -->

Render a list of typed results as one Rich table.

Replace `--output rich` with `--output json` to get an array.

Save the source as `02_table.py`.

```bash
pip install 'fastsprout[cli]'
python 02_table.py --output rich report
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/04_output/02_table.py"
```

## Result

```text
┏━━━━━━━┳━━━━━━━━━┓
┃ Job   ┃ Seconds ┃
┡━━━━━━━╇━━━━━━━━━┩
│ tests │ 48      │
│ build │ 17      │
└───────┴─────────┘
```
