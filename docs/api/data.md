# Data API

`DataR` routes entity operations to their backends and shares resources
within a context. A query selects records. A stream yields the results.
Use `DataS` for CRUD operations with application-facing schemas. See the
[data guide](../guide/data.md) or [run the SQLite tutorial](../tutorial/entity-operations.md).

::: fastsprout.data
    options:
      show_root_heading: false
      show_root_toc_entry: false
      members:
        - DataR
        - JoinedStream
        - Relationship
        - SimpleAsyncEntityStream
        - SimpleAsyncValueStream
