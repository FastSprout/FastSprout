# Interfaces Common API

Use `fastsprout.interfaces.common` to implement an interface that receives
bound actions from Boot.

::: fastsprout.interfaces.common
    options:
      show_root_heading: false
      show_root_toc_entry: false
      members:
        - ActionAdapterable
        - ActionScopeable
        - ModuleSelectionable
        - ModuleSelection
        - BoundAction
        - ActionGroup
        - Binding
        - Operation
        - all_in
        - declare_action
        - operation

## Share a service across interfaces

Use `@all_in` on a service to make its actions available to every compatible
interface you start with Boot. Pass group names to narrow the selection.

```python
from fastsprout.actions import action
from fastsprout.core import BaseSchema
from fastsprout.interfaces.common import all_in


class StockSchema(BaseSchema):
    available: int


@all_in("network", "console", exclude={"grpc"})
class StockService:
    @action
    async def count(self) -> StockSchema:
        return StockSchema(available=12)
```

| Group | Interfaces |
| --- | --- |
| `"network"` | `"rest"`, `"web"`, `"grpc"`, `"mcp"` |
| `"console"` | `"cli"`, `"tui"` |
| `"messaging"` | `"events"` |

Boot starts only the interfaces you configure. A method decorator such as
`@rest.get("/stock")` overrides the generated route for that method.
For messaging, a single typed `Event` argument identifies the subscription.
Use `@event(OrderEvent)` to map an event to a different request schema.

### Share a DataS service

With a mapped `BookEntity`, declare the service once. Each interface uses
the operations enabled on the service.

```python
from fastsprout.actions import DataS
from fastsprout.interfaces.common import all_in


@all_in
class BooksService(DataS[BookEntity]): ...
```

For example, the CLI command `books get --id <uuid>`, the TUI command
`/books get` and the REST route `GET /api/catalog/v1/books/{id}` all call
`BooksService.get` in version 1 of a module named `catalog`. MCP exposes
`catalog.books.get`, gRPC generates `catalog.v1.BooksService/Get`, and
Web builds a form for the identifier.

Select operations independently on REST, Web, gRPC, CLI, MCP and TUI.
For example, let HTTP clients read books and let operators add them from
the terminal.

```python
from fastsprout.interfaces.cli import cli
from fastsprout.interfaces.rest import rest


@rest.datas(operations={"list", "get"})
@cli.datas(operations={"list", "get", "create"})
class BooksService(DataS[BookEntity]):
    config = DataS.options(chunk_size=500)
```

Each selection can only narrow the operations enabled by the service.
Use `@rest` or `@cli` without arguments to expose all enabled operations.
An empty set hides CRUD operations and keeps custom actions available.
Generated CRUD operations do not subscribe to events.

## Network

[Share a worker with Network](../../guide/rest.md#share-a-worker-with-network)
shows how to select modules and mount applications by prefix.

::: fastsprout.interfaces.common.implementation.network.Network
    options:
      members:
        - __init__
        - include
        - asgi

::: fastsprout.interfaces.common.protocols.network.HTTPMountable

::: fastsprout.interfaces.common.protocols.network.Listenable
