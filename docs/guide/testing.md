# Database and broker test contexts

## Reusable service tests

`BaseTestService[Service]` discovers the service's actions and actions in
nested groups. It generates an input for each typed parameter, resolves
`Depends` normally, and checks the declared return type. Each action is a
separate pytest case. For iterators, it checks the first item and closes the
iterator when it supports closing. See the [service example](../learn/examples/testing/5-contracts/6-service.md)
and [nested groups example](../learn/examples/testing/5-contracts/7-service-groups.md).

Override the `service` fixture to provide dependencies or an isolated service;
use the `action_inputs` fixture to supply specific inputs, as shown in the
[inputs example](../learn/examples/testing/5-contracts/8-service-inputs.md).
The override is checked at runtime. Synthetic inputs cannot infer every domain
invariant. Actions run for real, so isolate databases and external dependencies.
The contract checks types and execution, not expected business results; write
separate assertions for business rules.

`BaseTestDataS` checks creation, retrieval, counting, listing, updates, patches,
upserts, and deletion through a data service. Specify the entity in
`BaseTestDataS[Entity]` and set `service` and `backend`. The suite generates
synthetic entities from their types and enters a fresh backend context for each test. The backend is an
async context factory that receives the entity class. See the
[DataS example](../learn/examples/testing/5-contracts/1-datas.md).
Pyright and mypy check the service, backend, and entity types. Enable
`missing-datas-test-config` in the FastSprout Pylint plugin to report missing
configuration before pytest runs. Existing fixtures can override the defaults.
The service must be constructible without arguments unless `data_service` is
overridden. Backend isolation and database compatibility depend on the chosen
backend; SQLite does not replace tests against the production database. The
backend must also be supported by the service's DataR configuration. SQLite's
test context temporarily binds entities process-wide, so avoid concurrent
tests of the same entity within one process.
`BaseTestDataS` also checks batch operations using two generated entities
with distinct identifiers and their changed versions.
It checks that getting a missing identifier returns `None`, deleting it returns
zero, and updating or patching it raises `FastSproutLookupError`.
Only enabled operations are checked; the other inherited tests are skipped.
See the [selected operations example](../learn/examples/testing/5-contracts/9-datas-selected.md).
Set `filter_schema` on a DataS service to use the same validated filters in
Python and REST. In the [books example](../learn/examples/testing/5-contracts/2-rest.md),
`await service.list(filters=BookFilterSchema(quantity=2))` and
`?quantity=2` select books with exactly two copies.
The default implementation compares each non-null value for equality.
Override `apply_filters` to return field predicates for ranges or search.
The contract tests compare the IDs and total returned by each backend with
the predicates evaluated on generated entities in memory. Add an explicit
test for the business meaning of a custom predicate.

For `find_all`, the suite also checks field conditions and synchronous and
asynchronous predicates using generated entities. For readable numeric fields with
`ge` or `le` constraints, it compares results at those limits and generated values.
It also validates generated values at and beyond `min_length`, `max_length`,
`gt`, `ge`, `lt`, and `le`.
If the boundary values cannot be generated or other constraints prevent the
check, that test is skipped. Enable the `disabled-field-constraint-test` Pylint
rule to detect an inherited constraint test that is disabled or left empty.

To supply domain-specific data, set `sample` and `updated_sample` or override
the `entity` and `updated_entity` fixtures. The updated entity must have the
same identifier and different values. Batch data can be overridden with the
`bulk_entities` and `bulk_updated_entities` fixtures. See the [override
example](../learn/examples/testing/5-contracts/5-datas-overrides.md). Generation cannot infer
every business rule or database constraint, so provide suitable data when
those constraints require it.

`BaseTestRestDataS[Entity]` runs the DataS contract and exercises the service
through REST. Declare the `service` and test `backend` as for `BaseTestDataS`.
The suite generates inputs, starts the module, and discovers its REST path.
It checks enabled CRUD and bulk operations, invalid request fields, and PATCH
when a patch schema is configured. Override the sample fixtures when domain
rules require specific data, or `rest_api` when the module needs custom setup.

The suites check shared behavior. Add tests for business rules, authorization,
and application-specific behavior; passing the suite does not establish full
application coverage.

See the [DataS contract example](../learn/examples/testing/5-contracts/1-datas.md)
and the [REST contract example](../learn/examples/testing/5-contracts/2-rest.md).
The [PATCH example](../learn/examples/testing/5-contracts/3-rest-patch.md)
uses the same suite with a patch schema.
The [batch example](../learn/examples/testing/5-contracts/4-datas-bulk.md)
checks DataS batch operations.

Install the database and broker test helpers:

```bash
pip install 'fastsprout[testing-data,testing-events]'
```

`testing.core` defines typed pytest phases. Use
`testing.data.TestSQLite(*entities)` when a test needs an in-memory database.
It yields a `TestSQLDatabase` with an `engine`, `session`, and `signpost`.

The context creates the selected tables, binds the entities, and removes the
tables on exit. It also restores previous entity bindings, including
inherited ones. A test can commit through DataR and read the result in another
transaction. Use a dedicated test database: the helper rejects existing tables
for the selected entities.

Pass `signpost=CRM` for an entity family declared with that source type.
The resulting `database.signpost` retains the concrete CRM type.

TestSQLite accepts a caller-owned `engine` and a `sessions` factory.
Caller-owned engines remain open after exit; selected tables are still
removed. Default session factories use `expire_on_commit=False`.

See the [SQLite example](../learn/examples/testing/2-data/1-sqlite.md).

## PostgreSQL

`TestPostgreSQL(*entities)` starts a disposable PostgreSQL container and reuses
the SQL context's table, session, and binding lifecycle. Pass a configured
`PostgresContainer`, an engine factory, or a session factory for native settings.
The default image is the public `postgres:18-alpine` image.

Container lifecycle tests require a local Docker API. Select them with the
docker marker:

```bash
uv run --extra testing-data \
  pytest src/tests/fastsprout/testing/data -m docker --no-cov
```

Use `pytest -m "not integration and not docker"` to skip external services
and local container tests.

GitLab CI runs database and broker integration tests against service containers
without Docker-in-Docker or privileged jobs. Each backend has its own jobs
for Python 3.12, 3.13, and 3.14. GitLab runs the service jobs one at a time
to limit cluster resource use. See
[documentation publishing](documentation.md) for the refs that skip repeat
verification.

For example, with an existing PostgreSQL service:

```bash
TEST_SERVICE_URL=postgresql+asyncpg://tester:testing@localhost:5432/heroes \
  uv run --extra testing-data pytest \
  src/tests/fastsprout/testing/data/test_services.py -m integration --no-cov
```

Broker service tests use `TEST_SERVICE_URL` and the corresponding class in
`src/tests/fastsprout/interfaces/events/backend/test_services.py`: `TestKafkaService`,
`TestNATSService`, or `TestRabbitMQService`. Each test uses its own route to
isolate messages on a shared service. Container factory configuration, startup
failure, cancellation, and cleanup contracts remain covered by unit tests;
the docker-marked tests additionally exercise a real local Docker runtime.

See the [PostgreSQL example](../learn/examples/testing/2-data/2-postgresql.md).

## MySQL and MariaDB

`TestMySQL(*entities)` and `TestMariaDB(*entities)` reuse the SQL context's
table, session, and binding lifecycle with the asyncmy driver. Pass a configured
`MySqlContainer`, an engine factory, or a session factory for native settings.
The default images are public `mysql:8.4` and `mariadb:11.4`; override `image=`
to select another version or registry.

See the [MySQL and MariaDB example](../learn/examples/testing/2-data/3-mysql.md).

## Oracle

`TestOracle(*entities)` runs Oracle Free with asynchronous `oracledb`
connections. Pass a configured `OracleDbContainer` to select credentials and
service, or engine/session factories for SQLAlchemy settings. The public
default image is `gvenzl/oracle-free:23-slim-faststart`; override `image=`
for another version or registry.

Oracle string columns need an explicit length, for example
`name: Field[str] = SQLField(max_length=100)`. The context preserves the model's
column definitions.

See the [Oracle example](../learn/examples/testing/2-data/4-oracle.md).

## RabbitMQ

Install `fastsprout[testing-events]` for `TestRabbitMQ()`. It starts a disposable
RabbitMQ container and yields a `RabbitMQBroker` implementing `Brokerable`.
Pass it to `EventBus` and register subscribers before publishing. Dispatch
connects the adapter and starts its consumers. A receiver which does not publish
calls `await adapter.start()` after registering its handlers.

Pass a configured `RabbitMqContainer`, a native broker factory, or an adapter
factory for native configuration. The public default image is
`rabbitmq:4.1.0-alpine`; `image=` selects another version or registry.
The context stops the adapter and removes its container on exit.

See the [RabbitMQ example](../learn/examples/testing/3-events/1-rabbitmq.md).

## Local event brokers

Local brokers use the same typed pytest phases without a Docker server.
The `@given` fixture creates the broker and closes it after `@then`.
The `@when` step publishes the event and waits for its subscribers.

- [In-memory subscriber results](../learn/examples/testing/3-events/2-in-memory.md)
- [Async queue delivery](../learn/examples/testing/3-events/3-async-queue.md)

## NATS

`TestNATS()` starts a disposable NATS container and yields a `NATSBroker`.
Pass a configured `NatsContainer`, native broker factory, or adapter factory for
native settings. Its public default image is `nats:2-alpine`.
The default Core NATS server delivers live messages without durable replay.

See the [NATS example](../learn/examples/testing/3-events/4-nats.md).

## Kafka

`TestKafka()` starts a disposable Kafka container and yields a `KafkaBroker`.
Pass a configured `KafkaContainer`, native broker factory, or adapter factory
for native settings. Its public default image is
`confluentinc/cp-kafka:7.6.0`. Partitions, consumer groups, offsets, and commits
remain available through the native Kafka API.

See the [Kafka example](../learn/examples/testing/3-events/5-kafka.md).

## REST

Install `fastsprout[rest,testing]` to test a REST app without Gunicorn or a
listening port. `TestRest(app)` runs the FastAPI lifespan and yields a native
`httpx.AsyncClient`. It shuts down the module resources after the client closes.

See the [REST pytest example](../learn/examples/testing/4-interfaces/1-rest.md).
