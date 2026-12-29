# Design

`DataF` lives in Data alongside the existing data APIs. Service fields use `DataF` directly. Its binary `open()` overloads provide a reader for `rb` and
a writer for `wb`. Both accept relative paths and use context managers to
manage resources.

`LocalFiles` uses worker threads for file operations and a temporary file
beside the destination. A successful write replaces the destination after
closing the temporary file. The temporary file is discarded on failure.

The S3 backend uses [aiobotocore](https://aiobotocore.aio-libs.org/en/stable/index.html)
with matching [published types](https://pypi.org/project/types-aiobotocore-s3/)
from the optional `s3` extra. Each action opens a client with the owning module's
bucket, region and optional endpoint. The SDK supplies credentials through its
standard chain. S3Settings accepts environment values only with an explicit
nonempty prefix. The SDK can resolve a default region, but only DataF or the
selected settings can set a custom endpoint. The writer sends bounded parts and completes the upload when
the context exits successfully. An interrupted multipart write attempts to
abort the upload. A bucket lifecycle policy can remove incomplete uploads if
the client cannot reach S3 to abort them.

Both backends support reading a byte count and iterating over bounded chunks.
A size is available when the backend provides it. Content type is optional.
Append and random access are outside this change.

Only the bucket view exposes `presign`. The SDK signs a GET or PUT for the
resolved key using Signature V4 and the current credentials. Signing requires
no object transfer. Signed requests bypass DataF transactions.

Each task groups nested file contexts into one batch and keeps clients open
through publication. Reopening the same store shares staged writes. A local
root is identified by its resolved path, a bucket by its endpoint and name.
Callers use a consistent root for each store. Creating a root or a temporary
workspace happens immediately. Working keys use the reserved `.fastsprout-`
prefix. A crash before publication can leave unreferenced staging keys.

The outermost successful exit locks each changed store with a local hard
link or an S3 conditional put. DataF verifies observed revisions, saves the
originals and writes one undo record on the first store. It publishes every
destination before deleting sources. Removing the undo record commits the
batch. A failed rollback keeps the locks and backups. Once the writer has
stopped, reopening the participants and calling `recover()` replays the
record if present and releases the locks. There is no automatic lock expiry.
Readers using direct filesystem calls or the S3 SDK may see a partial commit.

A transfer to another open view uses `to=`. The local backend copies files
directly. Matching S3 endpoints use conditional CopyObject or multipart
UploadPartCopy. Different endpoints, local-to-bucket transfers and denied
cross-bucket server copies use the bounded reader and writer.

A service declares `files: DataF = DataF.local(Settings)` or
`files: DataF = DataF.s3(Settings)`. Each declaration is a Core dependency
whose async generator resolves the owning module's settings at invocation.
Direct values and callable providers use the same factories. The action
scope closes the resource on success, error or cancellation. Calling `cd` returns a
view that shares the client and keeps its own relative path. `await files.cwd()`
returns the stored path without a backend request. `listdir`, `listdirp` and `walk`
reuse Data value streams. `listdirp` joins each child name to the requested
parent so the same view can consume each `Path` directly. Iteration advances the local scan or S3
paginator on demand. Awaiting the listing collects and sorts it. A walk groups
one directory at a time and preserves traversal order when awaited.

The listing keeps the backend's directory flag through filtering and limits.
File operations can skip directories without a metadata request for every
entry. A transfer uses the same view and single-file operations as a direct
call. Mapping entries to arbitrary values ends the file-specific API.
