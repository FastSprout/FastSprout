# Tasks

## 1. Typed S3 access for 0.4.0

- [ ] 1.1 Resolve the SDK and its published types together from PyPI, then verify async S3 access and type checking on the supported Python versions. Keep the dependency optional.
- [ ] 1.2 Add the module-scoped storage dependency and typed upload/download contract. Verify a streamed round trip, available metadata, and the missing-object error against an isolated S3-compatible endpoint.
- [ ] 1.3 Verify bounded buffering on a multi-chunk transfer and cleanup after early download exit, cancelled multipart upload, and module shutdown.
- [ ] 1.4 Add a runnable upload/download example using the installed package and check it with mypy and BasedPyright. Include a negative typing fixture for an invalid upload stream.
