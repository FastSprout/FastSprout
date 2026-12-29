# 2. Settings

<!-- example-source: examples/interfaces/cli/03_dependencies/02_settings.py -->

Read business settings from the active module.

The operator supplies the quantity. The module supplies the unit price.

Save the source as `02_settings.py`.

```bash
pip install 'fastsprout[cli]'
python 02_settings.py pricing --quantity 3
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/03_dependencies/02_settings.py"
```

## Result

```text
{"total":36}
```
