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

## Async files

See the [file operations](../guide/data.md#async-files-with-dataf) and
[S3 credentials and signed links](../guide/s3.md).

::: fastsprout.data.files.DataF
    options:
      members:
        - local
        - s3
        - cd
        - listdir
        - listdirp
        - walk
        - tempdir
        - recover

::: fastsprout.data.files.s3.S3Settings
    options:
      members:
        - bucket
        - region
        - endpoint

::: fastsprout.data.files.S3DataF
    options:
      members:
        - presign
