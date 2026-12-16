# 1. Websocket

<!-- example-source: examples/interfaces/rest/08_websocket/01_websocket.py -->

Run a WebSocket action using only FastSprout imports.

`Module.from_namespace(__name__)` selects the current Python module. REST
registers the action from its `@rest.websocket` declaration and passes the
active connection as the `WebSocket` argument.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/08_websocket/01_websocket.py"
```

## Result

```text
Hello, FastSprout!
```
