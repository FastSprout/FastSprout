# 1. Pod Browser

<!-- example-source: examples/interfaces/tui/03_applications/01_pod_browser.py -->

Find a failing pod in a read-only table with Vim keys.

Install `fastsprout[tui,testing-data]`.
Run `python pods.py`, press `/`, type `worker` and press Enter.
Press Enter again for details. Run `python pods.py pods` to print alerts.
The snapshot lives in temporary SQLite.

Save the source as `pods.py`.

```bash
python pods.py pods
```

## Source

```{.python}
--8<-- "examples/interfaces/tui/03_applications/01_pod_browser.py"
```

## Result

```text
[{"name":"worker","status":"CrashLoopBackOff","restarts":7}]
```
