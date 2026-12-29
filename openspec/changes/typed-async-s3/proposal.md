# Proposal

## Why

Deferred until after 0.4.0. FastSprout modules need a simple, typed way to upload and download
files from S3 without buffering entire files or managing SDK lifetimes in each
action.

## What Changes

- Provide optional async S3 access for storing and reading objects, including
  streamed transfers and typed file metadata.
- Use an existing async SDK and its published types. Keep bucket and endpoint
  configuration with the module and reuse its resource scope.
- Include a runnable example and a round trip test against an isolated
  S3-compatible service. Defer listing, presigned URLs, and a filesystem API.

## Capabilities

### New Capabilities

- `async-s3-storage`: Type-safe async upload and download against AWS S3 and
  configurable S3-compatible endpoints.

### Modified Capabilities

## Impact

Adds an optional SDK dependency, module resource integration, and storage usage
documentation. Core, Boot, DataR and HTTP action contracts need no new storage
responsibilities.
