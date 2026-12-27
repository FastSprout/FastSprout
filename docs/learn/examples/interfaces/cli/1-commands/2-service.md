# 2. Service

<!-- example-source: examples/interfaces/cli/01_commands/02_service.py -->

Group commands under a service and complete enum values.

Save the source as `02_service.py`.

```bash
pip install 'fastsprout[cli]'
python 02_service.py stock by-region
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/01_commands/02_service.py"
```

## Result

```text
[{"region":"north","available":5},{"region":"south","available":8}]
```
