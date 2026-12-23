# Async S3 Storage

## Purpose

Store and retrieve files from S3 using typed async operations and bounded memory.

## ADDED Requirements

### Requirement: Optional typed file transfers
FastSprout SHALL provide optional async upload and download for S3 object keys,
with typed byte streams and metadata such as content type and size when
available. Modules SHALL be able to configure a bucket and an S3-compatible
endpoint using existing module settings.

#### Scenario: An action stores and reads a file
- **WHEN** a module uploads an async byte stream to its configured bucket and downloads the same key
- **THEN** the downloaded bytes match the source and available metadata retains its declared types
- **AND** callers retain precise types in mypy and BasedPyright without casts or SDK response dictionaries in the public contract

#### Scenario: The object key does not exist
- **WHEN** a module downloads a missing key
- **THEN** it receives a FastSprout error that distinguishes a missing object from other storage failures

### Requirement: A transfer releases its resources
The integration SHALL bound buffering independently of object size and release
streams and incomplete transfers when consumers stop or fail.

#### Scenario: The caller stops reading
- **WHEN** the caller reads only the first chunk and exits or cancels
- **THEN** the download body is closed and the module can reuse its client for another request

#### Scenario: An upload is interrupted
- **WHEN** an in-progress multipart upload is cancelled or fails
- **THEN** outstanding transfer resources are released and incomplete multipart state is aborted

#### Scenario: The module shuts down
- **WHEN** the owning module activation ends
- **THEN** its storage client is closed by the existing resource scope
