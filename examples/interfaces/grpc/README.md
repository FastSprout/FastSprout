# GRPC Examples

Generate Python clients and inspect the service on port 50051 with `grpcurl`.

```bash
uv run --extra grpc fastsprout boot generate grpc --application examples.interfaces.grpc.01_methods.02_service:boot
uv run --extra grpc fastsprout boot run --application examples.interfaces.grpc.01_methods.02_service:boot
```

## 1. Methods

| File | Shows |
| --- | --- |
| [01_methods/01_price.py](01_methods/01_price.py) | Calculate a price in a unary gRPC method. |
| [01_methods/02_service.py](01_methods/02_service.py) | Generate a typed client for a quote and a stream of volume prices. |
