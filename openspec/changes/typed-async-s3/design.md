# Design

## Context

DataR owns entity routing and transactions. S3 objects are independent resources
and can use the module's existing dependency and resource scopes. A module can
use object storage from an action regardless of which interface invokes it.

## Goals / Non-Goals

**Goals:** Reuse a typed, async S3 SDK, provide a small API for file transfers,
and keep the client and streams scoped to their owners.

**Non-Goals:** A filesystem abstraction, new dependency injection, DataR
transactions, or a framework-owned S3 protocol implementation.

## Decisions

- Start with [aiobotocore](https://aiobotocore.aio-libs.org/en/stable/index.html)
  and its [published S3 types](https://types-aiobotocore.readthedocs.io/en/stable/types_aiobotocore_s3/).
  At implementation time, also check whether the
  [native async AWS SDK v4](https://aws.amazon.com/blogs/developer/announcing-developer-preview-aws-sdk-for-python-v4/)
  has reached general availability and meets the same endpoint, streaming and
  typing requirements. Install the selected backend from PyPI as an optional extra.
- Module settings supply the bucket, region and optional endpoint. Use the SDK's
  standard credential chain. Inject the storage dependency via the existing DI
  scope and reuse its client across calls within one module activation.
- Keep the application contract limited to the required file operations. Use a
  typed result for metadata and an async context manager for reading the body.
  Map missing objects to a stable storage error while retaining the SDK cause.
- An upload consumes chunks as needed. If a multipart upload is incomplete when
  cancelled or interrupted, abort it. Close a read stream on early exit,
  cancellation or failure, then close the client when its module stops.

Illustrative call site, with names to confirm during implementation:

```python
await files.upload(key, chunks, content_type="application/pdf")

async with files.download(key) as stored:
    async for chunk in stored:
        await write(chunk)
```

## Risks / Trade-offs

The SDK and its published type packages must be compatible across the supported
Python versions. S3-compatible endpoints may differ from AWS on multipart
behavior. Verify round trips and cleanup against a configured local endpoint,
using a file large enough to exercise multiple chunks.
