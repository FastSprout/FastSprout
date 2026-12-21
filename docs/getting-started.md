# 1. Your first action

Write an action that trims a task title and returns a typed draft. An HTTP
handler and a worker can call the same function.

## Install

Use Python 3.12, 3.13, or 3.14. Create a directory and install FastSprout:

```bash
mkdir fastsprout-tutorial
cd fastsprout-tutorial
python -m venv .venv
source .venv/bin/activate
python -m pip install fastsprout
mkdir -p docs_src/tutorial docs_src/data
```

Keep the environment active. Save each example at the path shown so later
steps can import it.

The first three steps use application actions. Add the SQL extra when you
reach [storing tasks](tutorial/entity-operations.md).

## Prepare a task title

Save this program as `docs_src/quickstart.py` in your tutorial directory.

<!-- example-source: docs_src/quickstart.py -->

```{.python}
--8<-- "docs_src/quickstart.py"
```

Run it from `fastsprout-tutorial`, the directory containing `docs_src`:

```bash
python -m docs_src.quickstart
```

## Result

```text
Write documentation
```

## What happened?

`NewTaskSchema` holds the input title. `TaskDraftSchema` holds the trimmed result. Both
inherit from `BaseSchema` and declare their fields with Python type annotations.

`@action` preserves the function's signature. Call `await prepare_task(...)`
to get a `TaskDraftSchema`. Try an empty title. The action accepts it because the
input schema checks the type, and no rule yet requires a nonempty title.

Continue to [2. Share a check between actions](tutorial/shared-checks.md).
