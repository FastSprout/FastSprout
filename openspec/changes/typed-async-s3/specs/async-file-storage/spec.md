# Async File Storage

## Purpose

Read and write binary files with the same async API on local storage and S3.

## ADDED Requirements

### Requirement: Backend-independent file access

Data SHALL expose `DataF` and `DataFable` with typed asynchronous `open`
contexts for reading and replacing files at relative paths. It SHALL provide
a local backend and an optional S3 backend.

#### Scenario: An action changes its file backend

- **WHEN** a module configures the same action with local storage or an S3 bucket
- **THEN** the action uses the same path, mode, read and write operations for either backend
- **AND** reading a missing file raises the same FastSprout error

#### Scenario: An action reads a large file

- **WHEN** a caller reads a byte count or iterates over an open file
- **THEN** it receives bytes without having to buffer the whole file
- **AND** available metadata is accessible through typed attributes
- **AND** leaving the read context closes the underlying body or file

### Requirement: Write context owns completion and cleanup

Both backends SHALL stage a successful replacement when its writer closes. Interrupted writes SHALL clean up the temporary local file or attempt
to abort the multipart upload.

#### Scenario: An action fails while replacing a file

- **WHEN** an error interrupts a write context before completion
- **THEN** the prior file remains available and the pending write is discarded

### Requirement: Action-scoped file declarations

A service SHALL declare a `DataF` field directly with either factory. Core
SHALL resolve literal values, settings types and callable providers for the
current action. The module SHALL NOT keep the client open between actions.

#### Scenario: Two modules share a service class

- **WHEN** a service declares `files: DataF = DataF.local(Settings)`
- **THEN** each action uses the root from its own module's settings

#### Scenario: A module uses the built-in bucket settings

- **WHEN** a caller supplies `S3Settings`, an instance or a provider returning nested settings to `DataF.s3`
- **THEN** the factory SHALL use the configured bucket, region and endpoint together
- **AND** the built-in settings SHALL require a bucket and ignore environment values unless a nonempty prefix is explicitly configured
- **AND** an endpoint outside HTTP or HTTPS SHALL fail validation before opening a client

#### Scenario: A module opts in to environment configuration

- **WHEN** a module declares `class FilesSettings(S3Settings, env_prefix="FILES_")`
- **THEN** its settings SHALL accept `FILES_BUCKET`, `FILES_REGION` and `FILES_ENDPOINT` with explicit arguments taking precedence
- **AND** the client SHALL ignore implicit endpoint overrides from AWS profiles and environment variables
- **AND** the SDK SHALL retain its credential chain and default region resolution

#### Scenario: Two modules share an S3 service

- **WHEN** two modules configure different subclasses of `S3Settings` and invoke the same service concurrently
- **THEN** each action SHALL open a client using its owning module's bucket, region and endpoint
- **AND** a missing required bucket in one module SHALL fail its activation without borrowing the other module's settings

#### Scenario: An S3 action finishes

- **WHEN** an action using `files: DataF = DataF.s3(Settings)` returns, fails or is cancelled
- **THEN** its client closes independently of concurrent actions
- **AND** the file view and directory views reject further use

#### Scenario: A settings declaration is incompatible

- **WHEN** a settings type has an incompatible root or bucket
- **THEN** mypy and Pyright reject the declaration

### Requirement: Shared file operations

Both DataF factories SHALL yield the same typed API for byte reads and writes,
copy, move, removal, existence checks, directory creation and temporary directories.

#### Scenario: An action moves a temporary file

- **WHEN** an action moves a file out of a temporary directory and the block exits
- **THEN** the destination remains and the temporary subtree is removed

### Requirement: Staged file transactions

Nested DataF factory contexts in one task SHALL share a transaction. The
outermost successful exit SHALL publish staged changes. Each participating
view SHALL read its own writes before publication.

#### Scenario: An action fails before commit

- **WHEN** an exception or cancellation interrupts a transaction
- **THEN** the original files remain and staged files are discarded

#### Scenario: An action completes a transaction

- **WHEN** the transaction exits successfully
- **THEN** the replacements and deletions become visible through DataF

#### Scenario: Another writer commits first

- **WHEN** a file revision in a changed store differs from the observed revision
- **THEN** DataF SHALL reject publication and preserve the competing write

#### Scenario: A writer stops during publication

- **WHEN** the stopped writer left a lock and the caller opens all participating stores and calls `recover()`
- **THEN** DataF SHALL restore the original files if the undo record exists
- **AND** it SHALL keep committed files if the record was removed
- **AND** incomplete rollback SHALL retain the locks and backups for retry

### Requirement: Transfer between file contexts

Single-file and directory stream copy and move SHALL accept a destination
view through `to=` and preserve the current view as the default.

#### Scenario: Move a selection across stores

- **WHEN** a caller moves selected files to another root or bucket
- **THEN** DataF SHALL publish all destinations before deleting any source
- **AND** a publication failure SHALL trigger rollback across participants

#### Scenario: Transfer large objects

- **WHEN** two buckets on one endpoint permit server-side copy
- **THEN** DataF SHALL use a conditional object copy or multipart copy
- **AND** transfers between backends without a shared copy mechanism SHALL use bounded chunks

### Requirement: Browse directories without changing shared state

DataF SHALL provide an awaitable current path, independent directory views
and typed Data streams for listing names and walking directories on both backends.
A view SHALL reuse the active backend without another context manager.

#### Scenario: Two actions share storage

- **WHEN** one action switches to a reports view and publishes a batch
- **THEN** its paths and temporary directories stay under reports
- **AND** the other action still sees the root directory

#### Scenario: A directory spans multiple S3 pages

- **WHEN** an action lists and walks the directory
- **THEN** awaiting the listing returns sorted names without directory markers
- **AND** each walk result separates directories from files

#### Scenario: An action consumes only the first entry

- **WHEN** a caller consumes the first name from a directory stream
- **THEN** no further S3 page is fetched and local scans close on early completion
- **AND** iterating the stream requires no full-directory sort

#### Scenario: An action awaits a directory walk

- **WHEN** the caller awaits a walk instead of iterating its rows
- **THEN** it receives all rows in the same top-down order

#### Scenario: An action lists paths in a subdirectory

- **WHEN** a caller streams `files.listdirp("reports")` on local storage or S3
- **THEN** each child SHALL be a `pathlib.Path` relative to the current view, including the `reports` parent
- **AND** the caller can pass it directly to the same view's file operations
- **AND** awaiting the listing SHALL collect the paths in sorted order

#### Scenario: An action processes a selection of files

- **WHEN** a caller uses `copy`, `move` or `remove` on a `listdir` or `listdirp` stream after filtering or limiting entries
- **THEN** the operation SHALL process selected files in backend order and skip directories
- **AND** transfers SHALL preserve each filename under the destination directory relative to the selected target view
- **AND** the first failure SHALL stop processing and an error leaving the file context SHALL abort the batch

#### Scenario: An action supplies a path-like object

- **WHEN** a caller supplies a `StrOrPath` (`str | bytes | os.PathLike[str] | os.PathLike[bytes]`) to DataF, a transaction or a listing operation
- **THEN** the operation SHALL decode byte paths as UTF-8 before applying the same relative path checks as for strings
- **AND** invalid UTF-8 SHALL raise `FastSproutValueError` on both backends
- **AND** moving a file SHALL use the same source path for copying and deletion
- **AND** `listdirp` SHALL keep returning `pathlib.Path` values

### Requirement: Temporary access to a single S3 object

An S3 view SHALL provide `presign` for GET and PUT using SDK credentials
and Signature V4. Local storage SHALL omit this capability.

#### Scenario: A recipient downloads an object

- **WHEN** an application signs a relative key from an S3 directory view
- **THEN** the link authorizes GET for the resolved key for 900 seconds by default, subject to the lifetime and permissions of the credentials

#### Scenario: A recipient uploads a file

- **WHEN** an application requests PUT with a lifetime of 300 seconds
- **THEN** the recipient can upload a raw file directly to that key using the signed URL

#### Scenario: Unsafe or unsupported signing options

- **WHEN** the path escapes the view, the method is neither GET nor PUT, or the lifetime is not an integer from 1 through 604800
- **THEN** DataF raises a FastSprout error before requesting a signature
