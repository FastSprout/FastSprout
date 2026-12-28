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
