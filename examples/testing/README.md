# TESTING Examples

Pytest fixtures and tests declare typed BDD phases. Share cases
through fixtures and base classes; property tests use Hypothesis. Database
contexts prepare isolated tables and restore entity bindings. Run container
examples with Docker using pytest -m integration.
Run from the repository root:

```bash
uv run --extra testing-data --extra testing-events pytest -p fastsprout.testing.core.plugin -o addopts= examples/testing/01_core/01_function_steps.py
```

Run the REST example without a server or a container:

```bash
uv run --extra rest --extra testing pytest -p fastsprout.testing.core.plugin -o addopts= examples/testing/04_interfaces/01_rest.py
```

Run the shared service contract examples:

```bash
uv run --extra rest --extra testing-data pytest -p fastsprout.testing.core.plugin -o addopts= examples/testing/05_contracts/*.py
```

## 1. Core

| File | Shows |
| --- | --- |
| [01_core/01_function_steps.py](01_core/01_function_steps.py) | Parse step texts into typed pytest parameters. |
| [01_core/02_method_steps.py](01_core/02_method_steps.py) | Write pytest cases once and inherit them for different providers. |
| [01_core/03_properties.py](01_core/03_properties.py) | Run typed Hypothesis properties through pytest. |

## 2. Data

| File | Shows |
| --- | --- |
| [02_data/01_sqlite.py](02_data/01_sqlite.py) | Reuse an isolated SQLite database across committed DataR operations. |
| [02_data/02_postgresql.py](02_data/02_postgresql.py) | Run the same DataR operations against PostgreSQL in a disposable container. |
| [02_data/03_mysql.py](02_data/03_mysql.py) | Run one reusable test against MySQL and MariaDB containers. |
| [02_data/04_oracle.py](02_data/04_oracle.py) | Run DataR operations against Oracle Free with an asynchronous driver. |

## 3. Events

| File | Shows |
| --- | --- |
| [03_events/01_rabbitmq.py](03_events/01_rabbitmq.py) | Deliver an EventBus event through a disposable RabbitMQ broker. |
| [03_events/02_in_memory.py](03_events/02_in_memory.py) | Test multiple subscribers with the local Bubus-backed broker. |
| [03_events/03_async_queue.py](03_events/03_async_queue.py) | Test local event delivery through an asyncio queue. |
| [03_events/04_nats.py](03_events/04_nats.py) | Deliver an EventBus event through a disposable NATS broker. |
| [03_events/05_kafka.py](03_events/05_kafka.py) | Run EventBus subscribers against a disposable Kafka broker. |

## 4. Interfaces

| File | Shows |
| --- | --- |
| [04_interfaces/01_rest.py](04_interfaces/01_rest.py) | Check HTTP request validation with pytest, without starting Gunicorn. |

## 5. Contracts

| File | Shows |
| --- | --- |
| [05_contracts/01_datas.py](05_contracts/01_datas.py) | Run the shared DataS checks with an isolated database and valid entity. |
| [05_contracts/02_rest.py](05_contracts/02_rest.py) | Run the DataS and REST contract tests without defining routes or fixtures. |
| [05_contracts/03_rest_patch.py](05_contracts/03_rest_patch.py) | The same REST contract also tests a configured PATCH schema. |
| [05_contracts/04_datas_bulk.py](05_contracts/04_datas_bulk.py) | Override synthetic batch data in the shared DataS checks. |
| [05_contracts/05_datas_overrides.py](05_contracts/05_datas_overrides.py) | Supply domain-specific samples to the shared DataS checks. |
| [05_contracts/06_service.py](05_contracts/06_service.py) | Check every action in a service with generated inputs. |
| [05_contracts/07_service_groups.py](05_contracts/07_service_groups.py) | Check actions in nested services without an interface adapter. |
| [05_contracts/08_service_inputs.py](05_contracts/08_service_inputs.py) | Provide domain-specific input to an automatically tested action. |
| [05_contracts/09_datas_selected.py](05_contracts/09_datas_selected.py) | Test a data service with only selected operations enabled. |
