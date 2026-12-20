# 2. Share a check between actions

A task title needs at least one non-whitespace character. Attach the same
check to the prepare and preview actions.

This program reuses `NewTaskSchema`, `TaskDraftSchema`, and title normalization from
[the first step](../getting-started.md). The new pieces are `require_title`
and `Depends`. Save it as `docs_src/tutorial/shared_checks.py`.

<!-- example-source: docs_src/tutorial/shared_checks.py -->

```{.python}
--8<-- "docs_src/tutorial/shared_checks.py"
```

Run it from your tutorial directory:

```bash
python -m docs_src.tutorial.shared_checks
```

## Result

```text
Prepared: Write documentation
Preview: Task: Write documentation
Rejected: Task title cannot be empty
```

## Why attach a dependency?

`Depends(require_title)` tells the action to run the check before its body.
The dependency requests `payload` by the same argument name used in the action.
If the check raises, the action stops and the caller receives the exception.

An endpoint or worker only calls the action. It does not call
`require_title` separately.

The `try` block handles the error for this demonstration. In an application,
the caller decides how to report it, such as a rejected command or an HTTP
error response.

Try giving `preview_task` an empty title too. Its dependency enforces the same
rule. Next, group these two operations in a service.

[Previous: Your first action](../getting-started.md) ·
[Next: Group related operations](services.md)
