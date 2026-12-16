# 4. Background Task

<!-- example-source: examples/interfaces/rest/09_application/04_background_task.py -->

The REST action receives `BackgroundTasks` directly and schedules a receipt after the response.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/09_application/04_background_task.py"
```

## Result

```text
{'status': 'accepted'}
Receipts: ['notebook']
```
