# 1. Provider

<!-- example-source: examples/interfaces/cli/03_dependencies/01_provider.py -->

Inject a service dependency without adding a command option.

Run `greeting --help` to check that the caller only supplies the name.

Save the source as `01_provider.py`.

```bash
pip install 'fastsprout[cli]'
python 01_provider.py greeting --name Ada
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/03_dependencies/01_provider.py"
```

## Result

```text
{"message":"Welcome, Ada!"}
```
