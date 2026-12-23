# 2. Server Sent Events

<!-- example-source: examples/interfaces/rest/07_streaming/02_server_sent_events.py -->

Send typed events over a server-sent event stream.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/07_streaming/02_server_sent_events.py"
```

## Result

```text
event: price
data: {"amount":12}
id: 12
event: price
data: {"amount":24}
id: 24
```
