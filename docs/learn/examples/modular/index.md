# Run two modules with Boot

Service A calculates a price. Service B requests a price through A's public
facade and applies its own budget policy. They are separate Python packages.
The adapter selects only Service B. Boot starts A from B's installed
dependencies.

## Run it

From the repository checkout, run:

```bash
cd examples/modular/module_service_b
uv sync --locked --extra runtime --group tests
uv run --no-sync python ../../boot/local.py
```

Expected output:

```text
quote-1: 3 items, total 37.50
```

## Facade and adapter

Service A exposes the pricing protocol and its public types:

```python
--8<-- "examples/modular/module_service_a/src/service_a/facade/__init__.py"
```

The adapter starts Boot and obtains Service B's facade from the active host:

```python
--8<-- "examples/boot/local.py"
```

See the [Modular guide](../../../guide/modular.md) for package metadata and
dependency graphs, and the [Boot API](../../../api/boot.md) for the adapter
and host contracts.
