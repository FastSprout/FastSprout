# 7. Connect actions in a workflow

Reuse `prepare_task` to check and trim the title. Then pass its `TaskDraftSchema`
to a second action that returns a draft with an uppercase title.
Save this program as `docs_src/tutorial/workflows.py`.

<!-- example-source: docs_src/tutorial/workflows.py -->

```{.python}
--8<-- "docs_src/tutorial/workflows.py"
```

Run it from your tutorial directory:

```bash
python -m docs_src.tutorial.workflows
```

## Result

```text
WRITE DOCUMENTATION
```

## Follow the result through the steps

`Workflow(prepare_task)` starts with an action that takes `NewTaskSchema` and returns
`TaskDraftSchema`. `.then(uppercase_title)` connects that result to the next action's
input. Their types remain available to the type checker.

Calling the workflow returns an async generator. Iteration starts execution,
runs the shared check, and passes each result to the next step. This example
emits one draft; the same interface can handle steps that emit no result or
multiple results.

See the [workflow guide](../guide/actions.md#workflows) for nested workflows,
concurrent forks, and branches selected by type.

[Previous: Queries](queries.md) · [Tutorial start](../getting-started.md)
