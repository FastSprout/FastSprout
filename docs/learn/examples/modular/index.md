# Run two modules with Boot

Service A calculates a price. Service B calls A's facade and checks the price
against its budget policy. The adapter selects only B. Boot starts A because
B's package declares it as a dependency.

## Install the wheels and run the adapter

[Download the example ZIP](../../../assets/modular-example.zip) and extract it.
It contains the adapter and the wheels for FastSprout, Service A, and Service B.

From the extracted directory, using Python 3.12–3.14:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install wheelhouse/*.whl
python local.py
```

Pip installs the bundled packages and resolves their other dependencies from
your package index.

Expected output:

```text
quote-1: 3 items, total 37.50
```

## Facade and adapter

Service A exposes the pricing protocol and its public types:

```{.python}
--8<-- "examples/modular/module_service_a/src/service_a/facade/__init__.py"
```

The adapter starts Boot and obtains Service B's facade from the active host:

```{.python}
--8<-- "examples/boot/local.py"
```

See the [Modular guide](../../../guide/modular.md) for package metadata and
dependency graphs, and the [Boot API](../../../api/boot.md) for the adapter
and host contracts.

## Call a nested service

`CatalogService` receives its `PricesService` through `Depends()`. The nested
service uses the settings owned by `Shop` and returns `21.75` for three items.
After installing the bundled wheels above, save this example as
`nested_groups.py` and run `python nested_groups.py`.

```{.python}
--8<-- "examples/boot/nested_groups.py"
```

## Return a group from a property

A service property can create a group on access. The group uses the owning
module's settings and stays valid until that module closes. Each access in this
example creates a new group; save the result to reuse the same instance.

After installing the bundled wheels above, save this example as
`property_groups.py` and run `python property_groups.py`.

```{.python}
--8<-- "examples/boot/property_groups.py"
```
