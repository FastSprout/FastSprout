# 1. Price

<!-- example-source: examples/interfaces/grpc/01_methods/01_price.py -->

Calculate a price in a unary gRPC method.

Save the source as `prices.py`. Run the action directly or start the server.

```bash
pip install 'fastsprout[grpc]'
python prices.py
fastsprout boot generate grpc --application prices:boot
fastsprout boot run --application prices:boot
```

Inspect `generated/grpc/prices_v0.proto` or run `grpcurl -plaintext 127.0.0.1:50051 list`.

## Source

```{.python}
--8<-- "examples/interfaces/grpc/01_methods/01_price.py"
```

## Result

```text
total=36
```
