## Why

Context providers can already return asynchronous values or yield resources, but their public types only accept synchronous schema values.

## What Changes

- Type all supported context provider forms and preserve structural resolver compatibility.
- Verify resource cleanup on successful and unsuccessful execution.
- Report invalid context requests as framework errors while retaining Python exception compatibility.
