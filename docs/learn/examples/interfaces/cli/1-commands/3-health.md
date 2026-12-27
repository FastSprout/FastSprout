# 3. Health

<!-- example-source: examples/interfaces/cli/01_commands/03_health.py -->

Expose a command without request parameters.

Save the source as `03_health.py`.

```bash
pip install 'fastsprout[cli]'
python 03_health.py health
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/01_commands/03_health.py"
```

## Result

```text
{"ready":true}
```
