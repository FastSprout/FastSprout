# Tasks

## 1. DataF for 0.4.0

- [x] 1.1 Resolve matching async S3 SDK and type packages. Keep S3 optional.
- [x] 1.2 Provide the typed binary file contract, local backend, and S3 backend.
- [x] 1.3 Test relative paths, missing files, replacement, cleanup, bounded reads, and multipart writes and cancellation.
- [x] 1.4 Document backend selection and verify the runnable example and rejected typing cases.

## 2. File operations

- [x] 2.1 Open local and S3 storage directly with DataF.local and DataF.s3.
- [x] 2.2 Share byte helpers, copy, move, remove, exists, mkdir and temporary directories.
- [x] 2.3 Stage file changes and compensate failed commits on both backends.
- [x] 2.4 Exercise both backends, typing and the runnable guide.

## 3. Directory navigation

- [x] 3.1 Verify cwd, independent cd views, listdir and walk across local storage, S3 pages and missing directories.
- [x] 3.2 Verify transactions and temporary directories respect the selected view and document single-context usage.
- [x] 3.3 Verify awaitable cwd, direct collection, typed stream operations and early termination of local scans and paginated S3 listings.
- [x] 3.4 Verify streamed and awaited `listdirp` paths round-trip through the current view on disk and S3.
- [x] 3.5 Verify streamed copy, move and removal after selection on both backends, including limits and failure handling.
- [x] 3.6 Accept `StrOrPath` inputs and verify custom path objects, validation and typed listings on both backends.
- [x] 3.7 Verify UTF-8 byte paths and byte-returning path-like objects on disk and S3.

## 4. Examples

- [x] 4.1 Publish numbered DataF and S3 chapters with runnable examples, shared S3 setup and recorded output.
- [x] 4.2 Verify each S3 example against an isolated S3 endpoint, including multipart completion, cancellation and cleanup.

## 5. Signed object links

- [x] 5.1 Sign scoped GET and PUT links on S3 views and check the method and expiration before signing.
- [x] 5.2 Verify direct upload and download through signed URLs and check the local and S3 typing contracts.
- [x] 5.3 Document SDK credentials, copy and move behavior and the numbered signing example.

## 6. Action-scoped file declarations

- [x] 6.1 Support direct DataF fields with literal values, typed module settings or a callable dependency.
- [x] 6.2 Check isolated module settings, concurrent actions, successful and exceptional cleanup, and invalid settings in both type checkers.
- [x] 6.3 Show local and S3 service fields in numbered examples and remove the module-lifetime client example.
- [x] 6.4 Provide reusable S3Settings, validate HTTP endpoints and accept whole settings from nested providers.
- [x] 6.5 Require an explicit environment prefix for S3Settings and prevent implicit SDK endpoint overrides.
- [x] 6.6 Verify independent bucket settings for concurrent modules using the same service and reject a missing module bucket.

## 7. Transaction boundaries

- [x] 7.1 Make the file context the transaction boundary for supported storage and reject unsupported guarantees before publishing changes.
- [x] 7.2 Verify failure recovery, concurrent writers and cross-bucket operations before retiring the explicit transaction API.
- [x] 7.3 Support `to=` on file and listing transfers across local roots and buckets.
- [x] 7.4 Verify native copy, multipart copy, bounded fallback and the two-bucket example.
