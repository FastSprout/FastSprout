# FastSprout { .fs-visually-hidden }

<div class="fs-brand" aria-label="FastSprout">
  <img src="assets/fastsprout-mark.svg" alt="" width="100" height="100">
  <span>FastSprout</span>
</div>

<p class="fs-lead">Write your business logic once. FastSprout handles the boilerplate.</p>

<p class="fs-badges">
<a href="https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/pipelines?ref=development"><img alt="Pipeline" src="https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/badges/development/pipeline.svg"></a>
<a href="https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/pipelines?ref=development"><img alt="Test coverage" src="https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/badges/development/coverage.svg?job=pytest%3A%20%5B3.12%5D&amp;key_text=test%20coverage&amp;key_width=92&amp;min_good=100"></a>
<a href="https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/pipelines?ref=development"><img alt="Type coverage" src="https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/badges/development/coverage.svg?job=type-coverage%3A%20%5B3.12%5D&amp;key_text=type%20coverage&amp;key_width=96&amp;min_good=100"></a>
</p>

<p class="fs-badges">
<a href="https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/blob/development/pyproject.toml"><img alt="Version" src="https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fgitlab.3dcra.eu%2Fopensource%2Ffastsprout%2Ffastsprout%2F-%2Fraw%2Fdevelopment%2Fpyproject.toml&amp;query=%24.project.version&amp;label=version"></a>
<a href="https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/blob/development/pyproject.toml"><img alt="Python" src="https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fgitlab.3dcra.eu%2Fopensource%2Ffastsprout%2Ffastsprout%2F-%2Fraw%2Fdevelopment%2Fpyproject.toml&amp;query=%24.project.requires-python&amp;label=python"></a>
<a href="https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/blob/development/LICENSE"><img alt="License" src="https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fgitlab.3dcra.eu%2Fopensource%2Ffastsprout%2Ffastsprout%2F-%2Fraw%2Fdevelopment%2Fpyproject.toml&amp;query=%24.project.license&amp;label=license"></a>
<a href="https://pypi.org/project/fastsprout/"><img alt="PyPI downloads" src="https://api.pepy.tech/badge/fastsprout"></a>
</p>

Write a typed action once and call it from an HTTP handler, a CLI command, or
a worker. Each caller uses the same inputs, results, and dependency checks.

[Features](features.md) ·
[Write your first action](https://fastsprout.dev/dev/getting-started/) ·
[Runnable examples](learn/examples/index.md) ·
[API reference](https://fastsprout.dev/dev/api/) ·
[Source](https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout) ·
[Contributing](https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/blob/development/CONTRIBUTING.txt) ·
[Changelog](https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/blob/development/CHANGELOG.txt)

## Install

Use Python 3.12, 3.13, or 3.14.

```bash
pip install 'fastsprout[standard]'
```

## What you can build

- Group related actions in a service. Pass their typed results between steps with `Workflow`.
- Use `DataS` for entity CRUD and pagination. Share a session across related SQL operations with `DataR`.
- Publish events with `EventBus`. Choose an in-process broker, RabbitMQ, NATS, or Kafka.
- Package modules separately and run them in one process with Boot.
- Test actions directly or use the pytest helpers to set up a database or broker.

## Security and license

Report vulnerabilities privately. The [security policy](https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/blob/development/SECURITY.md)
explains what to include. FastSprout uses the [Apache-2.0 license](https://gitlab.3dcra.eu/opensource/fastsprout/fastsprout/-/blob/development/LICENSE).
