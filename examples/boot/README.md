# Boot runtime composition

Run one module directly from the repository root, without an adapter:

```bash
uv run --extra modular python examples/boot/single_module.py
```

The adapter selects the modules it exposes. Boot starts their dependencies
from installed package metadata before running the adapter.

```python
from fastsprout.boot import Adapterable, Boot
from fastsprout.modular import Module
from service_b.facade import ServiceBSettings
from service_b.module import module


async def run(adapter: Adapterable) -> None:
    service_b = Module(
        module.facade, ServiceBSettings(), configure=module.configure
    )
    adapter.include(service_b)
    await Boot(adapter).run()
```

Inside `__call__`, the adapter uses `host.get(ServiceBFacade)` and calls
`await facade.prepare_quote(request)`. Each Boot run creates
a host and closes the modules when its adapters finish.

Installed modules expose lightweight facade entry points in `fastsprout.modules`
and local declarations in `fastsprout.implementations`. Consumers import the
public facade and contracts from `service_b.facade`.

To run the installed example, put the FastSprout, Service A and Service B
wheels in `wheelhouse/`. In a clean virtual environment, request only B.
Pip resolves A and FastSprout from its package requirements.

```bash
python -m pip install --find-links wheelhouse fastsprout-example-service-b
python -m pip check
python -I examples/boot/local.py
```

The example prints `quote-1: 3 items, total 37.50`.

## Generate a module

Install the optional CLI with `pip install 'fastsprout[boot]'` and run:

```bash
fastsprout boot new orders --destination ./orders --python 3.13
fastsprout boot new --help
```

The generated project includes module settings, a typed facade, pricing tests,
import rules, Git hooks and GitLab/GitHub CI. Dependencies are resolved from the
package index. `--layer` selects FastSprout layers and `--module` declares another
module's public facade and version requirement. Local checkout overrides are
available explicitly for unpublished development.

Git and the standard prek hook are set up automatically. If the destination is
inside a repository, that repository is reused. Documentation is opt-in with
`--docs`. Its settings reference and environment example come from
`pydantic-settings-export` when you build the site.
