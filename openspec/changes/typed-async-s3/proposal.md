# Proposal

## Why

Target 0.4.0. FastSprout actions need one typed async API for binary files.
Changing storage from a local directory to S3 should require a configuration
change in the owning module.

## What Changes

- Add `DataF` and `DataFable` to Data with async read and write contexts.
- Provide direct local and S3 factories, file operations, directory navigation, scoped temporary directories and automatic transactions.
- Transfer files and selected directory entries across local roots and buckets.
- Recover interrupted commits from a shared undo record and reject conflicting writers.
- Provide local and optional S3 backends with the same relative path, binary
  stream, missing file and write completion semantics.
- Sign short-lived GET and PUT URLs on S3 views using SDK credentials.
- Resolve module settings and open S3 clients for each action. Verify both backends and
  document how to swap them.

## Capabilities

### New Capabilities

- `async-file-storage` — Typed async file I/O with local and S3 backends.
