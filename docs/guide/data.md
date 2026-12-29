# DataS, DataR, and persistence

`DataS` supplies typed CRUD operations and their input and output schemas.
Extend it when a task needs a method such as `complete` or `archive`.

`DataR` routes reads and writes to the entity's backend, shares backend
resources, and finalizes or aborts the work on exit. DataS uses it internally.
Use DataR directly for persistence operations without a DataS schema.

## Which object does what?

| Object | Question it answers | In a task tracker |
| --- | --- | --- |
| `Task`, an `SQLEntity` | What is stored, and what are its fields and identity? | Task ID, title, completion flag |
| `SQLSignpost` | Which SQL session factory should this entity use? | The session factory for the task database |
| `DataR` | Which backend and open context should this operation use? | One context shared by the task service's calls |
| `DataS(Task)` or `DataS[Task]` | Which entity operations and schemas does the application expose? | Create tasks, get a task, list pending tasks, update completion |
| `Service` | Which operations belong together across entities or collaborators? | A task assignment operation that coordinates users, tasks, and notifications |
| `SQLQuery(Task)` | Which entities should an operation select? | Incomplete tasks, ordered and paginated |

Import `DataS` from `fastsprout.actions` and `DataR` from `fastsprout.data`.
DataS belongs to the application layer because it adds service contracts and
dependencies on top of data access.

## Learn it one step at a time

The tutorial introduces application actions first, then adds persistence:

1. [Store and retrieve tasks](../tutorial/entity-operations.md) with DataS.
2. [Roll back related writes](../tutorial/transactions.md) with a shared DataR.
3. [Select and page tasks](../tutorial/queries.md) with queries and streams.

The first data lesson includes the shared SQLite setup. Start with
[your first action](../getting-started.md) if you have not used FastSprout.

## What DataS adds to data access

| Need | DataS behavior | Runnable example |
| --- | --- | --- |
| Basic entity operations | Create, get, update, patch, delete, and upsert | [CRUD](../learn/examples/actions/2-action-group/2-crud-service/1-standard.md) |
| Different read and write contracts | Read, create, update, and patch schema settings; DTO field visibility | [Custom schemas](../learn/examples/actions/2-action-group/2-crud-service/4-custom-write-schemas.md) |
| Partial changes | Patch applies the supplied fields through its patch contract | [Update and patch](../learn/examples/actions/2-action-group/2-crud-service/3-update-and-patch.md) |
| Controlled operations | Enable selected operations and override application behavior | [Operation controls](../learn/examples/actions/2-action-group/2-crud-service/17-operation-controls.md) |
| Paged reads | `Page[ReadSchema]` contains `items`, `total`, `offset`, and `limit` | [Pagination](../learn/examples/actions/2-action-group/2-crud-service/15-query-pagination.md) |
| Reusable selections | Use one query for list, count, or other operations | [Reusable query](../learn/examples/actions/2-action-group/2-crud-service/16-reusable-query.md) |
| Larger writes | Bulk create, update, patch, delete, and upsert with chunked processing | [Bulk operations](../learn/examples/actions/2-action-group/2-crud-service/6-bulk-operations.md) |
| Shared checks | Service and per-operation dependencies | [Operation dependencies](../learn/examples/actions/2-action-group/2-crud-service/21-operation-dependencies.md) |
| Related data and result shapes | Nested entities, joins, and mapping | [Nested entities](../learn/examples/actions/2-action-group/2-crud-service/14-nested-entities.md), [joins](../learn/examples/actions/2-action-group/2-crud-service/12-joins.md), [mapping](../learn/examples/actions/2-action-group/2-crud-service/13-mapping.md) |

With default settings, DataS uses the entity as its read and write schema.
Configure separate schemas when callers should see or supply different fields.
For example, a task's create payload can accept its title while the read DTO
also exposes its generated identity. A restricted catalog can enable only reads;
an editing service can expose additional operations on the same entity.

`list` materializes a page of results; `find_all` materializes matching results.
Use `stream` when callers should consume results incrementally. For bulk
operations that return a lazy stream, iterate that stream to perform the work.
Chunk size controls processing memory; the surrounding DataR context determines
when the transaction settles.

## What DataR owns

DataR routes an entity to its backend and binds that entity's signpost for the
current context. Its `ability(Entity)` method returns the entity's persistence
capabilities. `stream(query)` supplies typed query results; `join(query)` starts
a routed join.

The SQL implementation shares one async session for each signpost touched in a
DataR context. Several service calls using that signpost therefore work with the
same session. Different signposts can point at different databases. Each
signpost settles its own transaction; coordinating an all-or-nothing operation
across databases requires an application-level strategy.

Consume database streams inside the DataR context that created them. On exit,
the context invalidates those streams and releases their resources. To settle
work before exit, call `finalize()` or `abort()` explicitly.

## Queries, streams, and joins

`SQLQuery(Entity)` describes a selection. Typed field comparisons such as
`Task.completed.eq(False)` can be reused with ordering and pagination. Queries
also accept Python predicates, including async predicates. The SQL backend
pushes supported conditions into SQL and evaluates remaining transformations
while consuming results.

Streams compose filtering, mapping, ordering, limits, projections, and joins.
The result type follows those transformations. Methods such as `count()` and
`first()` consume the stream. Use async iteration to process results as they
arrive. Sorting in memory or collecting a list still holds values in memory.

Continue with runnable examples for:

- [Typed query conditions](../learn/examples/data/2-stream/4-query-conditions.md).
- [SQL joins](../learn/examples/data/2-stream/5-query-joins.md) and
  [SQLAlchemy statements](../learn/examples/data/2-stream/6-sqlalchemy-query.md).
- [Routed joins](../learn/examples/data/2-stream/2-routed-join.md) and
  [mixed SQL and Python stages](../learn/examples/data/2-stream/7-mixed-join-stages.md).

## Dependency injection and change events

The example passes DataR explicitly to make the context boundary visible.
Operations declaring `datar: DataR = Depends()` receive a managed context
automatically, including DataS operations. Applications can override the
`DataR` provider when they need different configuration. Share an explicit
DataR when several calls must settle together. See
[data dependencies](../learn/examples/data/1-datar/3-dependencies.md) and
[action dependencies](dependencies.md).

When a DataR has an event bus, data changes can emit events after successful
commit. Aborted work discards its pending change events. See the
[data event example](../learn/examples/data/1-datar/2-events-subscriber.md) for
configuration and subscribers.

For complete signatures, use [Actions API](../api/actions.md),
[Data API](../api/data.md), and [SQL API](../api/sql.md). The
[Actions guide](actions.md) covers services and workflows around these data
operations.

## Async files with DataF

`DataF` opens local files and S3 objects through the same async API. Use
`"rb"` to read bytes and `"wb"` to replace a file. Paths are relative to the
local root or the S3 bucket.

Save the following code as `01_standard.py` and run `python 01_standard.py`.
It creates `storage/hello.txt` and prints `Hello, FastSprout!`.

```{.python}
--8<-- "examples/data/03_dataf/01_standard.py"
```

Try [listing files](../learn/examples/data/3-dataf/5-directory-listing.md),
[walking a directory tree](../learn/examples/data/3-dataf/6-walk.md) or
[reading a binary stream](../learn/examples/data/3-dataf/3-binary-stream.md).

Use `read_bytes(path)` and `write_bytes(path, data)` for small files. For
large files, iterate over the reader or call `read(size)`. Closing a writer
makes the new bytes available inside the current file context. DataF publishes
them when the outermost file context exits successfully.

### Declare a service field

```python
class Settings(BaseSettings):
    root: str


class NotesService(Service):
    files: DataF = DataF.local(Settings)
```

The service receives an open file view for each action. A fixed directory
works too, for example `files: DataF = DataF.local("notes")`. Use the view
inside the action. Its directory views expire with it. For standalone code,
keep using `async with DataF.local("notes") as files`.

Install `fastsprout[modular]` for the
[local service example](../learn/examples/data/3-dataf/12-service-settings.md).
The [S3 service example](../learn/examples/data/4-s3/10-module-settings.md)
uses the same field type and gets the bucket from the module.

### Manage files and directories

| Operation | Behavior |
| --- | --- |
| `await files.cwd()` | Get the current path relative to the storage root. |
| `await files.cd(path)` | Get a view of an existing subdirectory that shares the client. The original view stays unchanged. |
| `async for name in files.listdir()` | Stream immediate child names in backend order. |
| `await files.listdir()` | List immediate child names in sorted order. Pass a path to list a subdirectory. |
| `async for path in files.listdirp("reports")` | Stream `pathlib.Path` objects such as `Path("reports/current.csv")`. |
| `await files.listdirp("reports")` | Collect the same paths in sorted order. |
| `async for root, dirs, names in files.walk()` | Visit directories top down, one directory at a time. Paths are relative to the current view. |
| `await files.walk()` | Collect all directory rows in traversal order. |
| `await files.copy(src, dst)` | Replace the destination and keep the source. |
| `await files.move(src, dst)` | Stage the destination before removing the source. |
| `await files.remove(path)` | Delete a file. Pass `missing_ok=True` to allow a missing file. |
| `await files.exists(path)` | Check for a file or directory. Use `is_file` or `is_dir` for one kind. |
| `await files.mkdir(path)` | Create the directory and its parents. S3 uses a key ending in `/`. |
| `async with files.tempdir() as directory` | Get a relative path. Leaving the block removes its subtree, including on error. |

DataF accepts `str`, `bytes`, `os.PathLike[str]` and `os.PathLike[bytes]`
for the local root, file and directory paths, and stream destinations.
Import `StrOrPath` from `fastsprout.data.files` to annotate your own functions.
Both backends decode byte paths as UTF-8. Invalid byte sequences raise
`FastSproutValueError`. Even with byte paths, `listdir()` yields strings and
`listdirp()` yields `Path` objects.

Paths from `listdirp()` are relative to the current DataF view. Use
`path.name` and `path.suffix` to inspect a path. Read its contents with
`await files.read_bytes(path)` so the operation uses the configured backend.
Calling `path.read_bytes()` would access the process's local filesystem.

Directory streams are single-use. Use `await files.listdir().first()`
for just one name or `await files.listdir().take(10).to_list()` for up to ten
names in backend order. A short read closes the local scan or stops fetching
S3 pages. Awaiting the full listing sorts every name in memory. Walking a tree
groups the current directory into two lists before visiting its children.

### Copy, move or remove selected files

```python
await (
    files.listdirp("inbox").filter(lambda p: p.suffix == ".csv").copy("backup")
)
await (
    files.listdir("inbox")
    .filter(lambda name: name.endswith(".csv"))
    .move("sent")
)
await files.listdirp("inbox").filter(lambda p: p.suffix == ".tmp").remove()
```

Each call consumes one listing. `copy()` and `move()` take a destination
directory relative to the current view. They preserve filenames and replace
existing files with the same name. `remove()` deletes selected files.
All three skip subdirectories. `take()` and `drop()` count entries before
directories are skipped.

Files are processed one at a time in backend order. The first failure
stops the stream. Let the error leave the file context to discard earlier
changes in the batch. The [stream actions example](../learn/examples/data/3-dataf/8-stream-actions.md)
runs all three operations in a temporary directory.

Reading or removing a missing file raises `DataFileNotFoundError`. Use
relative paths without `..`. Keep the parent view to return to it. Local
directory listings skip symlinks. On S3, listing and temporary cleanup need
permission to list the relevant prefix. Cleanup also needs delete access.

### Publish a batch

Open the participating stores together. Use `to=` for another directory
view, local root or bucket. Omit it to stay in the current view.

```python
async with DataF.local("inbox") as inbox, DataF.local("archive") as archive:
    await inbox.copy("manifest.txt", "latest.txt", to=archive)
    await (
        inbox.listdirp()
        .filter(lambda p: p.suffix == ".csv")
        .move("reports", to=archive)
    )
```

Nested contexts in the same async task share a transaction. You can read
the staged files immediately. An exception or cancellation that leaves a
context aborts the batch, even if an outer block catches the exception.
Compare the [successful commit](../learn/examples/data/3-dataf/10-transaction.md)
with [rollback after a missing input](../learn/examples/data/3-dataf/11-rollback.md).

At commit, DataF locks each changed store, checks file revisions and saves
the original contents. A conflicting writer raises `FastSproutRuntimeError`.
DataF writes all destinations before deleting sources. If publication fails,
it restores the previous files. Allow space for both staged files and backups.

### Recover an interrupted commit

If the writer stops during publication, the lock blocks normal DataF access.
Stop all writers first. Reopen the original roots and buckets together and
call `recover()` before any other file operation.

```python
async with DataF.local("inbox") as inbox, DataF.local("archive"):
    await inbox.recover()
```

Recovery restores the originals when the undo record still exists. Once
the commit has removed that record, recovery keeps the new files and clears
the remaining locks. Never delete `.fastsprout-` files by hand during recovery.

Use the same root for all writers. Separate processes using raw filesystem
calls, S3 clients or signed URLs can see intermediate changes and bypass the
locks. Directory roots and temporary workspaces are created immediately.
An interruption before locking can leave hidden staging files.

### Using DataF with S3

The [S3 guide](s3.md) shows how to configure a bucket, transfer files in
chunks, work with prefixes and recover from an interrupted upload.
