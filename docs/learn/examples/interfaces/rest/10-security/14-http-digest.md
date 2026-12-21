# 14. Http Digest

<!-- example-source: examples/interfaces/rest/10_security/14_http_digest.py -->

Read a Digest authorization header.

HTTPDigest parses the header; the application must verify the credentials.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/10_security/14_http_digest.py"
```

## Result

```text
{'scheme': 'Digest'}
401
```
