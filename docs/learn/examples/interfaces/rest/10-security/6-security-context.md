# 6. Security Context

<!-- example-source: examples/interfaces/rest/10_security/06_security_context.py -->

Use the same action context in a native security dependency and its action. The context provider receives the module's settings.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/10_security/06_security_context.py"
```

## Result

```text
{'tenant': 'demo', 'name': 'Ada'}
```
