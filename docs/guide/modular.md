# Modular packages

FastSprout Modular lets you build a monolith from independently versioned Python packages. Each module exposes a facade and owns its settings. Consumers import public contracts from that facade, while Boot starts the selected modules and their installed dependencies.

This guide follows the [Service A and Service B example](https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/tree/development/examples/modular). Service A calculates prices. Service B requests a price and applies its own quote policy.

## A public facade

Service A defines the public operation as a protocol. The facade declares the group and exports the types consumers need.

```python
from typing import Protocol

from fastsprout.core import Depends
from fastsprout.modular import Facade

from ..contracts.pricing import Price, PriceRequest
from ..domain.pricing import InvalidQuantity
from ..settings import ServiceASettings


class Pricingable(Protocol):
    async def calculate(self, request: PriceRequest) -> Price: ...


class ServiceAFacade(Facade):
    pricing: Pricingable

    def __init__(self, pricing: Pricingable = Depends()) -> None:
        self.pricing = pricing
```

The full `service_a.facade` also exposes its public names using `__all__`. Consumers import `PriceRequest`, `Price`, `InvalidQuantity`, settings and the facade from `service_a.facade`, including in type annotations. Internal actions and implementation files are not the consumer API. Use `help(ServiceAFacade)` to inspect the facade.

## Bind the implementation

The module declaration connects the protocol to the native action group. Importing the declaration does not start the module.

```python
from fastsprout.core import DependencyInjector
from fastsprout.modular import Module

from .actions.pricing import Pricing
from .facade import Pricingable, ServiceAFacade, ServiceASettings


def configure(injector: DependencyInjector) -> None:
    if ServiceASettings not in injector.dependency_providers:
        settings = ServiceASettings()
        injector.dependency_providers[ServiceASettings] = lambda: settings
    injector.dependency_providers[Pricingable] = Pricing


module: Module[ServiceAFacade, ServiceASettings] = Module(
    ServiceAFacade, configure=configure
)
```

`Pricing` is an `@action` class. Its `calculate` action receives `ServiceASettings` through `Depends()` and applies A's pricing policy. The default provider above constructs settings during activation if the caller did not supply them. For explicit configuration, pass a settings instance to `Module(ServiceAFacade, settings, configure=configure)`.

## Package metadata

Service A is a Python distribution. Its `pyproject.toml` identifies the package and exposes the public facade and module declaration to Boot:

```toml
[project]
name = "fastsprout-example-service-a"
version = "0.1.0"
dependencies = ["fastsprout[modular]>=0.2.0,<1"]

[project.optional-dependencies]
runtime = []

[project.entry-points."fastsprout.modules"]
service_a = "service_a.facade:ServiceAFacade"

[project.entry-points."fastsprout.implementations"]
service_a = "service_a.module:module"
```

The matching entry-point names connect the public facade to its local module declaration. The `runtime` extra is where a package can declare implementation-only dependencies. The example's extra is empty.

Service B declares its dependency on A as an ordinary package requirement:

```toml
[project]
name = "fastsprout-example-service-b"
version = "0.1.0"
dependencies = [
    "fastsprout[modular]>=0.2.0,<1",
    "fastsprout-example-service-a>=0.1.0,<1",
]
```

Pip resolves compatible distribution versions and installs them. This also makes A's public Python types available to B's type checker. Boot reads installed package metadata to discover the module relationship and entry points, then activates the modules. Pip does not start them. Installing a dependency alone does not mean its facade is used.

```mermaid
graph LR
    B[Service B distribution] -->|declares dependency| A[Service A distribution]
    A -->|requires| FS[FastSprout]
    B -->|requires| FS
```

The checked-in examples use explicit local `uv` sources because the example packages are developed together. For published packages, use the configured package index. Install the selected providers' `runtime` extras when they declare implementation dependencies.

## Consume another module

B imports A's public facade and request type, and asks for the facade through dependency injection:

```python
from fastsprout.core import Depends
from service_a.facade import PriceRequest, ServiceAFacade

pricing_module_dependency: ServiceAFacade = Depends()

# Inside B's action:
# price = await pricing_module.pricing.calculate(PriceRequest(quantity=3))
```

The complete [`prepare_quote` action](https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/blob/development/examples/modular/module_service_b/src/service_b/actions/prepare_quote.py) also receives B's settings and request context. A's pricing action uses A's settings, not B's.

```mermaid
graph LR
    Adapter --> B[Service B facade]
    B --> Quote[prepare_quote]
    Quote --> A[Service A facade]
    A --> Pricing[pricing.calculate]
```

This graph shows calls in the example, unlike the metadata graph above. Automatic graph generation is planned; these diagrams are illustrative.

## Run the monolith

From the repository checkout, install the example packages and run the complete adapter:

```bash
cd examples/modular/module_service_b
uv sync --locked --extra runtime --group tests
uv run --no-sync python ../../boot/local.py
```

The [adapter source](https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/blob/development/examples/boot/local.py) selects B using `adapter.include(module)` and runs `await Boot(adapter).run()`. Boot discovers A through the installed metadata, starts dependencies before the adapter, and closes module resources after adapters finish. The adapter obtains B with `host.get(ServiceBFacade)`.

Each module owns its settings. Request context can flow from B to A without replacing either module's configuration. Concurrent invocations keep their own context. A resource opened by a child action closes in that task before the action returns; a child may reuse an active parent resource, which remains owned by the parent.

To generate a module project, see the [Boot example](https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/blob/development/examples/boot/README.md). Extracting the same module into a microservice is a future goal before 1.0, not a supported deployment mode yet.
