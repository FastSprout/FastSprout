# gRPC

Use `@grpc` to expose a function or service to clients that speak Protobuf.
Boot generates the service definition, Python messages, client stubs and type
hints from the same actions the server runs. Request fields come from the
schema. Boot resolves `Depends()` inside the module.

## Generate a client

Save this example as `prices.py`. The service has a unary method and a
server stream. Each value the generator yields becomes one response.

```{.python}
--8<-- "examples/interfaces/grpc/01_methods/02_service.py"
```

```bash
pip install 'fastsprout[grpc]'
fastsprout boot generate grpc --application prices:boot
fastsprout boot run --application prices:boot
```

The generator opens the selected modules without starting listeners or
running console commands. It writes one contract per module and major
version under `generated/grpc/`. Set `--output` to change the directory.
If the application declares several modes, pass the same `--mode` to both
commands.

| File | Purpose |
| --- | --- |
| `prices_v0.proto` | Portable contract for clients in any Protobuf language |
| `prices_v0_pb2.py` | Request and response messages |
| `prices_v0_pb2_grpc.py` | Python client and server stubs |
| `prices_v0_pb2.pyi`, `prices_v0_pb2_grpc.pyi` | Parameter and return types for editors and type checkers |

The example uses `v0`. An installed module at version `1.4.0` uses `v1`.
A local module without version metadata defaults to `v0`.

## Call the service

In a second terminal, save this file as `generated/grpc/client.py` and run
`python generated/grpc/client.py` in the same environment.

```python
import grpc
from prices_v0_pb2 import OrderSchema
from prices_v0_pb2_grpc import PricesServiceStub

with grpc.insecure_channel("127.0.0.1:50051") as channel:
    client = PricesServiceStub(channel)
    request = OrderSchema(quantity=3)
    print(client.Quote(request).total)
    print([price.total for price in client.Volumes(request)])
```

```text
36
[12, 24, 36]
```

The listener binds to loopback by default. Change the port with
`GRPC(port=50052)`. Keep plaintext traffic on a trusted network.

## Update a collection

For a field such as `tags: list[str] | None = None`, the generated client
uses a nested message. Leave `tags` unset to keep the current tags. Send
an empty message to clear them, or set `values` to replace them.

```python
clear_request.tags.SetInParent()
replace_request.tags.values.extend(["sale", "new"])
```

Maps use `request.labels.values.update({"size": "small"})`. Required
collections and fields imported from an existing Protobuf contract keep
their native Protobuf representation. If a published contract already uses
a bare repeated field or map for an optional collection, publish the new
shape under a new major version and regenerate the client.

## Inspect a running server

With `grpcurl` installed, use reflection to inspect and call the service
without a local copy of the contract.

```bash
grpcurl -plaintext 127.0.0.1:50051 list
grpcurl -plaintext 127.0.0.1:50051 describe prices.v0.PricesService
grpcurl -plaintext -d '{"quantity":3}' 127.0.0.1:50051 prices.v0.PricesService/Volumes
```

A request with `quantity=0` fails schema validation and returns
`INVALID_ARGUMENT`. Unhandled action failures return `INTERNAL`.

## Check compatibility

Keep a reviewed copy of the generated `.proto` files in version control.
Run this check against that directory before regenerating clients.

```bash
fastsprout boot generate grpc --application prices:boot --check
```

Keep the generated contracts for one Boot mode in a dedicated directory.
The check treats every `.proto` file there as part of the baseline and leaves
the files unchanged. It rejects missing or removed contracts, removed fields
and methods, removed or renumbered enum values, changes to field types or
numbers, and changes between unary and streaming responses. Generation also checks an existing
contract before replacing it. The check covers wire declarations. Test
business rules and Pydantic constraints separately.

Field numbers derive from field names. Adding or reordering fields keeps
existing numbers stable. A collision stops generation. For an incompatible
change, publish a new major version and generate its contract separately.

## Share a module with Web

[The shared pricing example](web.md#share-a-module-with-grpc) runs NiceGUI
and gRPC in one worker. Call `pricing.v0.PricingService/Quote` with
`grpcurl`. The original JSON byte endpoint `/pricing/quote` remains
available to existing clients. Reflection lists the Protobuf services.

## Import messages from a proto3 file

Install `fastsprout[grpc]` and save this contract as `books.proto`.

```proto
syntax = "proto3";

message Book {
  int32 id = 7;
  optional string title = 2;
  repeated string tags = 3;
}
```

```bash
fastsprout boot generate schema books.proto --output schemas.py
```

Use the generated model directly in an action.

```python
from schemas import BookSchema

book = BookSchema(id=12)
assert book.title is None
assert book.tags == []
```

The compiler resolves imports relative to the input directory. The generated
annotations retain field numbers and wire types, including `int32` for `id`.
The command imports messages and enums only. Define RPC implementations in
your module. Boot rejects proto2, explicit `oneof` groups, enum aliases and
ambiguous Python names. Pick a new output file when regenerating schemas.

## Generate services from an existing contract

Save this file as `stock.proto`.

```proto
syntax = "proto3";
package warehouse.v1;

message StockRequest { int32 id = 7; }
message Stock { int32 amount = 3; }

service Inventory {
  rpc GetStock(StockRequest) returns (Stock);
  rpc WatchStock(StockRequest) returns (stream Stock);
}
```

For an existing project, choose a new Python package directory.

```bash
fastsprout boot generate service stock.proto --output src/stock
```

Boot writes `src/stock/contracts/schemas.py` and `src/stock/actions/service.py`
with their package initializers. It leaves project settings, Git and startup
configuration alone. Without `--output`, the target is `generated/stock`.

To create an installable module with a gRPC listener instead, run these
commands in a directory that contains `stock.proto`.

```bash
fastsprout boot new inventory --proto stock.proto
cd inventory
uv sync --extra runtime
uv run --no-sync fastsprout boot run --application inventory.boot:boot
```

In either case, Boot generates one `@all_in` service per service in the
input file. Replace the stubs with your own logic. For example, the
following methods use the request ID as a sample stock count.

```python
import typing

from fastsprout.interfaces.common import all_in
from fastsprout.interfaces.grpc import grpc

from ..contracts import schemas


@all_in
class InventoryService:
    @grpc.method("warehouse.v1", "Inventory", "GetStock")
    async def get_stock(
        self, request: schemas.StockRequestSchema
    ) -> schemas.StockSchema:
        return schemas.StockSchema(amount=request.id)

    @grpc.method("warehouse.v1", "Inventory", "WatchStock")
    async def watch_stock(
        self, request: schemas.StockRequestSchema
    ) -> typing.AsyncIterator[schemas.StockSchema]:
        yield schemas.StockSchema(amount=request.id)
        yield schemas.StockSchema(amount=request.id + 1)
```

The Python method `get_stock` keeps the original RPC address
`/warehouse.v1.Inventory/GetStock`. Update the generated placeholder tests
when you implement each method. The generator supports unary calls and
server streams. It rejects client streams, bidirectional streams and
names that collide after conversion to Python.
