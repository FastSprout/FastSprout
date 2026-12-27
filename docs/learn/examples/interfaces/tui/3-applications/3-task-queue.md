# 3. Task Queue

<!-- example-source: examples/interfaces/tui/03_applications/03_task_queue.py -->

Work through a queue with keyboard shortcuts and session state.

Install `fastsprout[tui,testing]`. Save as `queue_app.py` and run `fastsprout boot run --application queue_app:boot`.
Press F6 to inspect the queue, F7 to finish the first job and F6 again.
The queue resets when you exit. Run `python queue_app.py` for a headless check.

## Source

```{.python}
--8<-- "examples/interfaces/tui/03_applications/03_task_queue.py"
```

## Result

```text
Print label 2
```
