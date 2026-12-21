# 4. Store and retrieve tasks

Use `DataS(TaskEntity)` to save a task with `create` and find it by ID with
`get`. The `TaskService` from the previous step still handles title checks
and formatting. An application operation can call both services.

## Enable SQL support

Install SQL support and the SQLite driver:

```bash
python -m pip install 'fastsprout[data-sql]' aiosqlite
```

## Create and get a task

The example setup supplies `TaskEntity` with `id`, `title`, and `completed`
fields, plus a fresh in-memory database. The service is `DataS(TaskEntity)`.
Save the shared setup under **SQLite setup and TaskEntity** below as
`docs_src/data/common.py`, then save this program as `docs_src/data/quickstart.py`.

<!-- example-source: docs_src/data/quickstart.py -->

```{.python}
--8<-- "docs_src/data/quickstart.py"
```

Run it from your tutorial directory:

```bash
python -m docs_src.data.quickstart
```

## Result

```text
Created: 1 Write documentation
Found: 1 Write documentation
Missing: None
```

## What DataS handles

`create` writes the entity and returns its read representation. `get` looks up
its ID and returns the entity, or `None` when it does not exist. This example
uses the entity as its default input and output schema.

DataS also supplies update, patch, delete, count, list, and bulk operations.
You can later choose separate input and output schemas and extend
`DataS[TaskEntity]` with application methods. See the [Data guide](../guide/data.md#what-datas-adds-to-data-access)
when you need those options.

<details markdown="1">
<summary>SQLite setup and TaskEntity</summary>

The examples share this file, `docs_src/data/common.py`:

```{.python}
--8<-- "docs_src/data/common.py"
```

`SQLSignpost` connects the entity to its session factory. `database()` prepares
the tables and registers a dependency provider that gives each top-level
service call a managed data context. It disposes the engine when the example
ends. The next step makes the context boundary explicit so several calls can
share a transaction.

</details>

In this setup, each successful service call commits independently.

[Previous: Services](services.md) ·
[Next: Roll back related writes](transactions.md)
