# Service B

`fastsprout-example-service-b` asks Service A for a price, then checks it
against its own budget policy. Import B's public types from `service_b.facade`.

```python
from service_b.facade import ServiceBFacade, ServiceBSettings

settings = ServiceBSettings()
help(ServiceBFacade)
```

Boot starts Service A before Service B in the same process. Service B's module
declaration binds its own settings and actions. FastSprout does not yet support
running these modules in separate processes.

## Included layers

- `core`
- `actions`
- `modular`

## Public module dependencies

- `fastsprout-example-service-a<1,>=0.1.0` exposes `service_a.facade:ServiceAFacade`.

See [configuration](configuration.md) for environment variables and validation,
[the public API](api.md) for exported types, and [development](development.md)
for checks and host composition.
