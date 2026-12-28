# MCP

Expose an action as a tool that an MCP client can discover and call over
Streamable HTTP. FastSprout derives the tool description from the docstring
and the input and output schemas from the action signature. The client
supplies business inputs. Boot resolves `Depends()` in the active module.

## Run a service

Save this file as `prices.py`. Running the file directly uses the MCP SDK
in memory. Running it with Boot starts Gunicorn.

```{.python}
--8<-- "examples/interfaces/mcp/01_tools/01_service.py"
```

```bash
pip install 'fastsprout[mcp,testing]'
python prices.py
fastsprout boot run --application prices:boot
```

Connect an MCP client to `http://127.0.0.1:8000/mcp/`. The default bind
address is local. Restrict access to trusted clients before exposing tools
over a network.

The tool name starts with the module name. A service with one action uses
the service name without the `Service` suffix. For a service with several
actions, FastSprout appends the action name. Use `@mcp` on a service to
publish the group, or on individual actions to select a subset.

## Share an action with REST and Events

Save this example as `catalog.py`. For the REST URL below, set the project
version to `0.1.0` in the adjacent `pyproject.toml`.

```{.python}
--8<-- "examples/boot/catalog.py"
```

```bash
pip install 'fastsprout[mcp,rest,events]'
UNIT_PRICE=18 fastsprout boot run --application catalog:boot
```

Call `catalog.quote` with these arguments in your MCP client.

```json
{"request": {"quantity": 2}}
```

The same action accepts an HTTP request with the order fields in the body.

```bash
curl -H 'Content-Type: application/json' -d '{"quantity":2}' http://127.0.0.1:8000/api/catalog/v0/quote
```

Both return `{"total":36}`. A [subscriber](events.md#use-an-event-as-an-action-input)
can invoke the same action with an `OrderEvent`. Boot starts the module once
per worker and closes it when both groups finish.

## Run a local tool over stdio

For a client that starts a subprocess, save the following as `prices.py`
and install `fastsprout[mcp]`. Set the client's working directory to the
folder containing the file.

```{.python}
--8<-- "examples/boot/prices.py"
```

Set the client command to `fastsprout` with these arguments.

```json
["boot", "run", "--application", "prices:boot"]
```

The client can now call `prices.quote`. Console reserves stdin and stdout
for protocol messages. Write diagnostics to stderr. Boot rejects a second
terminal interface in the same process.

## Limit tool discovery

By default, the mount sees all modules selected for Network. To expose tools
only from the catalog while REST also serves orders, reuse the same module
declarations.

```python
tools = MCP(prefix="/tools")
tools.include(catalog)
boot = Boot(Network(REST(), tools), modules=(catalog, orders))
```

The client URL now ends in `/tools/`. Duplicate tool names and streaming
actions fail at startup. Each tool call returns one result. Invalid arguments
and action failures appear as tool errors.
