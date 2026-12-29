# 2. Service

<!-- example-source: examples/interfaces/grpc/01_methods/02_service.py -->

Generate a typed client for a quote and a stream of volume prices.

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
--8<-- "examples/interfaces/grpc/01_methods/02_service.py"
```

## Result

```text
12
24
36
```
