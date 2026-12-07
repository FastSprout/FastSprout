# ServiceB

`fastsprout-example-service-b` is an independently versioned FastSprout module.
Its public API is available through `service_b.facade`.

```python
from service_b.facade import ServiceBFacade, ServiceBSettings

settings = ServiceBSettings()
help(ServiceBFacade)
```

The host creates settings and binds actions. The module starts inside a modular
monolith and keeps the same source when deployed separately.

## Included layers

- `core`
- `actions`
- `modular`

## Public module dependencies

- `fastsprout-example-service-a<1,>=0.1.0` exposes `service_a.facade:ServiceAFacade`.

See [configuration](configuration.md) for environment variables and validation,
[the public API](api.md) for exported types, and [development](development.md)
for checks and host composition.
