# 3. Group related operations

Put the checked `prepare_task` and `preview_task` actions from
[the previous step](shared-checks.md) on one service object.
Save this program as `docs_src/tutorial/services.py`.

<!-- example-source: docs_src/tutorial/services.py -->

```{.python}
--8<-- "docs_src/tutorial/services.py"
```

Run it from your tutorial directory:

```bash
python -m docs_src.tutorial.services
```

## Result

```text
Prepared: Write documentation
Preview: Task: Write documentation
Rejected: Task title cannot be empty
```

## What the service adds

`TaskService` inherits from `Service`. Its `prepare` and `preview` attributes
reuse the actions you already wrote. Their input and result types remain
available, and the shared title check still runs. The failed preview call
shows that grouping an action preserves its dependency behavior.

A service can also define public async methods, request collaborators with
`Depends`, and call other services. See
[services and dependency injection](../guide/actions.md#services-and-dependency-injection).

[Previous: Shared checks](shared-checks.md) ·
[Next: Store and retrieve tasks](entity-operations.md)
