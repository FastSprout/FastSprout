# DATA Examples

The data layer routes entities to persistence backends through DataR.
It provides CRUD capabilities, streams, joins, and data events. The SQL
examples use in-memory SQLite and the development dependency `aiosqlite`.
Run from the repository root:

```bash
uv run --extra data-sql --extra events python examples/data/01_datar/01_smart_router.py
```

Run the DataF examples locally. For the S3 chapter, set `FILES_BUCKET` to
an existing test bucket. Examples 1 through 9 use local storage if you
leave it unset. Examples 10 through 12 require credentials. For transfers
between buckets, set `FILES_ARCHIVE_BUCKET` to a second test bucket.
Examples 1 through 12 share [common.py](04_s3/common.py). Example 13
reads `CATALOG_STORAGE__BUCKET` and `ORDERS_STORAGE__BUCKET` independently.

```bash
uv run python examples/data/03_dataf/01_standard.py
uv run --extra modular python examples/data/03_dataf/12_service_settings.py
uv run --extra modular --extra s3 python examples/data/04_s3/01_standard.py
```

## 1. DataR

| File | Shows |
| --- | --- |
| [01_datar/01_smart_router.py](01_datar/01_smart_router.py) | Create a hero, finalize the write, and query it in the same DataR context. |
| [01_datar/02_events_subscriber.py](01_datar/02_events_subscriber.py) | Publish a typed CreateEvent when DataR persists an entity. |
| [01_datar/03_dependencies.py](01_datar/03_dependencies.py) | Guard direct backend operations with dependencies configured on DataR. |

## 2. Stream

| File | Shows |
| --- | --- |
| [02_stream/01_joined_stream.py](02_stream/01_joined_stream.py) | Join three entity streams without a router or database. |
| [02_stream/02_routed_join.py](02_stream/02_routed_join.py) | Join entities from two separate databases through their signposts. |
| [02_stream/03_nested_joins.py](02_stream/03_nested_joins.py) | Compose a SQL join with another stream or an already joined stream. |
| [02_stream/04_query_conditions.py](02_stream/04_query_conditions.py) | Build field conditions once and reuse them in Query and stream.filter. |
| [02_stream/05_query_joins.py](02_stream/05_query_joins.py) | Read three entities with one SQL query and typed tuple results. |
| [02_stream/06_sqlalchemy_query.py](02_stream/06_sqlalchemy_query.py) | Combine a SQLAlchemy aggregate query with SQLQuery conditions and paging. |
| [02_stream/07_mixed_join_stages.py](02_stream/07_mixed_join_stages.py) | Continue a SQL query join with a stream join across two databases. |

## 3. DataF

| File | Shows |
| --- | --- |
| [03_dataf/01_standard.py](03_dataf/01_standard.py) | Write a file and read it back with DataF. |
| [03_dataf/02_paths.py](03_dataf/02_paths.py) | Pass text, UTF-8 bytes and path objects to the same function. |
| [03_dataf/03_binary_stream.py](03_dataf/03_binary_stream.py) | Write a report in parts and count its bytes without loading the whole file. |
| [03_dataf/04_directories.py](03_dataf/04_directories.py) | Work in a subdirectory while keeping the original view at the root. |
| [03_dataf/05_directory_listing.py](03_dataf/05_directory_listing.py) | List names with listdir and read matching paths with listdirp. |
| [03_dataf/06_walk.py](03_dataf/06_walk.py) | Walk a directory tree and print each directory with its children. |
| [03_dataf/07_copy_move_remove.py](03_dataf/07_copy_move_remove.py) | Copy a draft, publish the copy under a new name and remove the draft. |
| [03_dataf/08_stream_actions.py](03_dataf/08_stream_actions.py) | Back up CSV files, move them to an archive and remove temporary files. |
| [03_dataf/09_temporary_directory.py](03_dataf/09_temporary_directory.py) | Keep a finished file after its temporary directory is removed. |
| [03_dataf/10_transaction.py](03_dataf/10_transaction.py) | Publish a report and keep its previous contents in the same commit. |
| [03_dataf/11_rollback.py](03_dataf/11_rollback.py) | Keep the last published report when a required input is missing. |
| [03_dataf/12_service_settings.py](03_dataf/12_service_settings.py) | Resolve a service's file root from the active module. |

## 4. S3

| File | Shows |
| --- | --- |
| [04_s3/01_standard.py](04_s3/01_standard.py) | Write an object and read it back from the same bucket. |
| [04_s3/02_upload.py](04_s3/02_upload.py) | Upload a local file in chunks without loading it all into memory. |
| [04_s3/03_download.py](04_s3/03_download.py) | Download an object into a local file and check its size. |
| [04_s3/04_object_reader.py](04_s3/04_object_reader.py) | Inspect the object size and read only its first four bytes. |
| [04_s3/05_prefixes.py](04_s3/05_prefixes.py) | List direct children of an S3 prefix and walk the keys below it. |
| [04_s3/06_archive_objects.py](04_s3/06_archive_objects.py) | Move CSV objects to an archive and keep the other keys in place. |
| [04_s3/07_multipart_upload.py](04_s3/07_multipart_upload.py) | Write six MiB in one-MiB chunks to trigger a multipart upload on S3. |
| [04_s3/08_interrupted_upload.py](04_s3/08_interrupted_upload.py) | Keep the previous object when an input disappears during a multipart write. |
| [04_s3/09_temporary_prefix.py](04_s3/09_temporary_prefix.py) | Keep a published object and discard the temporary keys used to build it. |
| [04_s3/10_module_settings.py](04_s3/10_module_settings.py) | Open an S3 client for each action using the module's settings. |
| [04_s3/11_presigned_urls.py](04_s3/11_presigned_urls.py) | Grant direct upload and download access to one object for five minutes. |
| [04_s3/12_between_buckets.py](04_s3/12_between_buckets.py) | Copy an invoice and move a batch to a second bucket. |
| [04_s3/13_module_buckets.py](04_s3/13_module_buckets.py) | Check the same report in two modules with separate S3 settings. |
