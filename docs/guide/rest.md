# REST

REST exposes actions from selected modules as HTTP endpoints and WebSocket
routes using FastAPI. Use it to give clients an API for the same operations
your application calls in Python. FastAPI validates HTTP requests and
generates OpenAPI documentation for the exposed routes.

[Actions](actions.md) define the operations and their dependencies.
[Modular](modular.md) packages them with module settings. Choose which modules
to expose with `REST.include()`. [Boot](../reference/modular-boot.md) starts
those modules and their module dependencies, binds their actions, and closes
module resources at shutdown.
REST turns the selected actions into routes using their interface declarations.
[Common](../api/interfaces/common.md) supplies the declarations and bindings
shared by interfaces.

A facade lets other modules use a module's public API. REST exposure is
separate: `@rest` selects a service or an action for HTTP, so a module does not
need a facade solely to publish routes.

For example, the [service example](../learn/examples/interfaces/rest/1-decorators/2-service.md)
exposes `PricesService.calculate`. A request to its generated route:

```http
POST /api/02-service/v0/prices HTTP/1.1
Content-Type: application/json

{"quantity": 2}
```

returns `{"amount": 24}`. The module name and major version form the default
route prefix; [URLs and API documentation](#urls-and-api-documentation) explains
how to change it.

The REST extra also installs Boot and Modular.

```bash
pip install 'fastsprout[rest]'
```

Put `@rest` on a service to expose its actions, or decorate an individual
action. Without `@rest` on the service, only methods decorated for REST are
published; its other actions remain callable in Python. The
[selected methods example](../learn/examples/interfaces/rest/1-decorators/4-selected-methods.md)
shows both. For actions defined in the current Python module, use
`api.include(Module.from_namespace(__name__))`. Start the configured REST mode
with Boot or export `app = api.asgi(Boot(api))` for an ASGI server.
Gunicorn starts a FastAPI lifespan in each worker. Boot opens the selected
modules at startup and closes them at shutdown. REST receives only the bound
actions and their metadata. The [request validation example](../learn/examples/interfaces/rest/3-requests/1-validate-request.md)
shows how to run the same app with Gunicorn.

## Send and receive files

Import `Path` from `fastsprout.core`. It is Python's `pathlib.Path`. A Python
caller passes a local file. An HTTP client sends a multipart field named
`document` and receives the file as an attachment.

```python
from fastsprout.core import Path
from fastsprout.interfaces.rest import rest


@rest.post()
async def download(document: Path) -> Path:
    return document
```

REST gives each upload a temporary directory and keeps the file available
until the response and its background tasks finish. To keep the file, copy it
before returning. A text field containing a server path fails validation.
A download uses the file name and leaves the server directory private.
Only return files the caller may read.

Use [DataF to read chunks](../learn/examples/interfaces/rest/3-requests/4-upload.md)
or declare a [schema with a title and a file](../learn/examples/interfaces/rest/3-requests/5-optional-upload.md).
Use `list[Path]` for repeated files. To rename a multipart field, see the
[File alias example](../learn/examples/interfaces/rest/3-requests/8-file.md).
The [download example](../learn/examples/interfaces/rest/4-responses/3-download.md)
shows the request and response headers.

## Configure an internal dependency

If Orders depends on Catalog through its package metadata, use
`Boot(network, modules=(orders,), internal=(catalog,))` to provide Catalog's
settings while exposing only Orders. Catalog's
routes stay private. Omit the declaration to load the installed default.
Boot rejects unused declarations before starting the modules.

## Observe action results

Use `Middleware` from `fastsprout.core` as a service field or in an action's
`dependencies` list. For example, `audit = Middleware(open_audit, on_result=record)`
resolves `open_audit` through the same injector as `Depends`. The synchronous
`record` callback receives the Python result before serialization. Observers
run in reverse order. A generator action signals completion with `None`.
Handle errors and cancellation around the provider's `yield` and release
resources in `finally`.

A dependency factory that exposes nested actions must declare the concrete
action group as its return type. Other function dependencies run when the
action is called, so they can use the current request.

## Run with Boot and Gunicorn

Save this declaration as `server.py` in a project with a `[project]` version
in `pyproject.toml`.

```python
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Module


class GreetingSchema(BaseSchema):
    message: str


@rest.query
async def greeting() -> GreetingSchema:
    return GreetingSchema(message="Hello, FastSprout!")


api = REST()
network = Network(api)
boot = Boot(network, modules=(Module.from_namespace(__name__),))
```

Start the application from the project directory.

```bash
fastsprout boot run --application server:boot
```

`FASTSPROUT_REST_BIND` sets the listening address and defaults to
`127.0.0.1:8000`. `FASTSPROUT_REST_WORKERS` sets the number of workers and
defaults to one. Each worker opens and closes its own modules. Module settings
remain on the module declaration.

To add native routes or configure the FastAPI lifespan, pass a callback to
`REST(configure=...)`. The callback receives the application in each worker.
For work that must run once before workers start, pass a synchronous callback
to `Network(api, before_start=...)`.

## Share a worker with Network

Use `Network` when several interfaces need the same running modules. For
example, to serve the greeting above under both `/api` and `/preview`,
replace the network declaration in `server.py`.

```python
network = Network(api, REST(prefix="/preview"))
```

Run `fastsprout boot run --application server:boot` as before. Both prefixes
expose the same actions. Each worker opens the module once. The module name
and major version still follow the prefix. Native routes added with
`configure` also live under that interface's prefix.

Each HTTP interface supplies a `prefix` and a `build_asgi(actions)` method
that returns a Starlette application with relative routes. A site at `/`
handles requests left over after the other mounts. Duplicate or nested
non-root prefixes fail at startup.

A native listener supplies a `port` and an async context manager
`listen(actions)`. Use one Gunicorn worker for this setup. Each listener
needs its own port, separate from HTTP. If a listener fails to start,
Network closes the earlier listeners and HTTP applications before Boot
releases the modules.

## Run an example

Install FastSprout with REST and testing support.

```bash
pip install 'fastsprout[rest,testing]'
```

For the CRUD examples, install the additional dependencies listed in
[CRUD examples](#crud-examples).
The [multiple-modules example](#multiple-modules-example) also needs two
module files alongside the example.

Save the example using the filename above its source and create `pyproject.toml` in the same directory:

```toml
[project]
name = "rest-example"
version = "0.1.0"
```

```bash
python 01_validate_request.py
```

The filename and project version determine the mount path. For example,
`01_validate_request.py` with version `0.1.0` mounts at
`/api/01-validate-request/v0`.
The HTTP examples use FastSprout's `TestREST` to run the app lifespan and send
requests without opening a port. The WebSocket example uses `TestClient`
from `fastsprout.testing.interfaces` for `websocket_connect()`.

### Multiple modules example

Save these files next to `05_multiple_modules.py` and the `pyproject.toml`
shown above.

`catalog.py`:

```{.python}
--8<-- "examples/interfaces/rest/09_application/catalog.py"
```

`orders.py`:

```{.python}
--8<-- "examples/interfaces/rest/09_application/orders.py"
```

Run the example with `python 05_multiple_modules.py`.

## Application factory

Use a factory to pass options to the FastAPI constructor. The factory uses
the constructor passed by REST, so versioned OpenAPI still works.

```python
app = api.asgi(
    Boot(api),
    factory=lambda application: application(title="Catalog", lifespan=lifespan),
)
```

The state yielded by `lifespan` is available as `request.state` in actions.
Constructor options depend on the installed FastAPI version. For example,
FastAPI 0.166 accepts `telemetry={"tracing": False}`.

Register application error handlers with `@api.exception_handler(ErrorType)`
before calling `api.asgi()` or starting Boot. Each handler receives the
exception and returns a response. Handlers can be synchronous or asynchronous;
synchronous handlers run in a worker thread. See the [exception handler example](../learn/examples/interfaces/rest/9-application/3-exception-handler.md).

## URLs and API documentation

REST mounts each module at `/api/{module}/v{major}`. The module segment uses
the installed distribution name, the namespace's last component (the script
filename when run directly), or the inline facade class name without `Facade`.
REST converts that name to kebab-case.

The major comes from the installed distribution version or the closest
source project's `[project].version`. For example, Catalog version `2.4.1`
mounts at `/api/catalog/v2`. REST requires a module version at startup.

Use `REST(prefix="/public")` for `/public/catalog/v2`, or `REST(prefix="")` for
`/catalog/v2`. Each module and major has its own Swagger UI at `/docs`, ReDoc
at `/redoc`, and schema at `/openapi.json` relative to its mount.
Two modules can expose the same method and route. Within one mount, each method
and OpenAPI path template must be unique. Parameter names and converters do not
distinguish OpenAPI operations. Routes with a `:path` catch-all are registered
after ordinary routes. Among routes with the same number of parameters, typed
converters such as `:int` are registered before unconstrained string parameters.
For otherwise matching paths, `:int` is registered before `:float`, which also
accepts integers.
FastAPI generates these from the action's Python types, validation constraints,
and docstrings.
On Python 3.14, a method named `list` with a `list[...]` annotation can fail
when Python evaluates the annotation. Until this is resolved, add
`from __future__ import annotations` at the top of that module.
Configure the FastAPI app's title, description, contact, license and other
OpenAPI metadata before startup; the versioned schemas use those settings and
retain the module's major version.
A custom `app.openapi` function runs for each version. During the call,
`app.routes`, `app.router`, `app.version`, `app.servers`,
`app.root_path_in_servers`, and `app.openapi_schema` refer to that version.
References captured before the call still point to the original objects.
FastAPI's `docs_url`, `redoc_url`, `openapi_url` and Swagger UI settings also
apply within each versioned API. Set `redoc_url = None` to disable ReDoc, or
`openapi_url = None` to disable the schema and documentation pages.

Exception handlers registered on the FastAPI app before startup also apply to
actions in each versioned API. Register handlers before starting the server.
Dependencies added to `app.router.dependencies` before startup also apply to
every action in each versioned API, including their OpenAPI security metadata.
On FastAPI versions that support `Depends(scope="lifespan")`, each versioned API
initializes those dependencies at startup, reuses them across requests, and
closes them at shutdown. A custom server must run the supplied ASGI lifespan.
`Request.url_for()` follows FastAPI's route lookup: if the same route name is
present in multiple majors, it resolves to the first registered match.

Synchronous actions run in a worker thread for HTTP requests. FastSprout and
FastAPI dependencies are resolved before the action runs. A direct synchronous
call can resolve ordinary synchronous providers. Asynchronous and yield-based
providers require an async invocation and raise a FastSprout error on a direct
synchronous call.

When async code calls a synchronous service action, make the called action async
if the service has an async `Depends` field. Pylint reports this case when it
can identify the service, action, and dependency statically; Pyright does not
check the execution context of a synchronous call.

If an action has positional-only request inputs, make its FastSprout
dependencies keyword-only. REST rejects signatures where hiding a dependency
would shift a request input into its slot.

## Route conventions

`@rest.query` maps to GET. Declare its request and response with `Schema`
types. A query can omit the request or stream items of a `Schema` type.
An unclassified action in a REST service maps to POST. Generated path segments
use kebab-case. `ItemModelService` contributes
`item-model`, and `lookup_item` contributes `lookup-item`. A service with
several actions also uses the action name as a suffix. The first parameter of
a flat action becomes its path key if it is required and scalar. Other scalar
inputs stay in the query string. Nested groups contribute path segments and
expose scalar inputs as query arguments. Action query keys use kebab-case by
default. Set `Query(alias=...)` to specify a public key. An `OrdersService`
in a v2 module can expose
`GET /api/catalog/v2/orders/42/lookup?limit=2` and
`GET /api/catalog/v2/orders/item-model/lookup-item?item-id=3`.

Fields in a `Query()` schema also use kebab-case in OpenAPI. Existing schema
input names remain accepted, and explicit aliases stay unchanged. The
[query example](../learn/examples/interfaces/rest/3-requests/2-query.md)
uses `price-limit` without declaring an alias.

Run the [nested routes example](../learn/examples/interfaces/rest/2-routing/1-nested-routes.md) to
see how the nested service and its action name form the route. The
[request validation example](../learn/examples/interfaces/rest/3-requests/1-validate-request.md)
shows both a valid JSON body and the response to an invalid one.

The [native router example](../learn/examples/interfaces/rest/9-application/1-native-router.md)
adds `GET /items` with `app.include_router(router)` on the same FastAPI app
that serves the versioned module routes. The native router defines its own URLs.
The [path parameter example](../learn/examples/interfaces/rest/2-routing/2-path-parameter.md)
shows how FastAPI binds `/items/{id}` to the integer field in a request
schema. The action does not need a facade when other modules do not use it.
Use `fastsprout.core.Field` on the schema field for an alias or validation.
Pass a path to
`@rest.get()` when you need a specific URL. REST validates that template
during startup.
`@rest.connect()` registers a CONNECT handler like FastAPI's
`add_api_route(..., methods=["CONNECT"])`. It does not create a tunnel.

Configure FastAPI route options on the service and override them on an action:

```python
from typing import Annotated

from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Query, rest


class PriceRequestSchema(BaseSchema):
    quantity: int


class PriceSchema(BaseSchema):
    amount: int


@rest(tags=["prices"])
class PricesService:
    @rest.query(summary="Calculate price", tags=["quotes"])
    async def calculate(
        self, request: Annotated[PriceRequestSchema, Query()]
    ) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)
```

The method's supplied options replace the service's values. A decorated
subclass overrides only the options it supplies and inherits the rest from its
base classes. Options left out on an action are inherited from its nearest
enclosing service. FastAPI application and router defaults still apply.
Route dependencies use `fastsprout.core.Depends`.
FastAPI's `response_model_include`, `response_model_exclude`, `response_model_by_alias`,
and `response_model_exclude_unset`, `response_model_exclude_defaults`, and
`response_model_exclude_none` options control serialization of the return annotation.
On FastAPI versions that support them, `max_body_size` and `form_limits` can
also be set per route. Older versions report an unsupported option at startup.

Set a route's response status by name, for example
`@rest.post(status_code="HTTP_201_CREATED")` or
`@rest.query(status_code="HTTP_202_ACCEPTED", response_class=PlainTextResponseSchema)`.
Import `PlainTextResponseSchema` from `fastsprout.interfaces.rest`.
A service can set these defaults for its actions; an explicit `None` on an
action clears a service default. FastAPI uses the action's return
annotation for the response schema. For `HTTP_204_NO_CONTENT`, return `None`.
An action can also return a `ResponseSchema` from `fastsprout.interfaces.rest`
when it needs to set the response body, status, or headers itself. For
`ResponseSchema | ItemSchema`, REST uses `ItemSchema` for response validation
and OpenAPI; a returned response passes through.
The same applies when the union is declared as a type alias.
See the [response types example](../learn/examples/interfaces/rest/4-responses/1-response-types.md).
The [custom response example](../learn/examples/interfaces/rest/4-responses/2-custom-response.md)
returns a CSV attachment and copies the request ID from a typed `Header`.
FastSprout runs the action in its module scope. FastAPI sends the response's
body, status, and headers directly. Set `response_class` to document the media
type in OpenAPI.

`Request` and `BackgroundTasks` are available from `fastsprout.interfaces.rest`.
Use `fastsprout.core.Depends` for dependencies, including those that need the
HTTP request. Use `fastsprout.interfaces.rest.Security` for FastAPI security
dependencies.
`Body`, `Cookie`, `File`, and `Path` are available from the same package for
native FastAPI parameter declarations. Use `fastsprout.interfaces.rest.Path`
for URL parameters and `fastsprout.core.Path` for files. See the
[cookies example](../learn/examples/interfaces/rest/3-requests/6-cookies.md).
Security schemes such as `HTTPBasic`, `OAuth2PasswordBearer`, and
`APIKeyHeader` are also available from `fastsprout.interfaces.rest`.
See the [HTTP Basic example](../learn/examples/interfaces/rest/10-security/7-basic.md).
Security providers can also use module settings through `Depends()`; see the
[security settings example](../learn/examples/interfaces/rest/10-security/2-security-settings.md).
Core dependencies nested in `Security` can be overridden by their module. A
FastAPI override takes precedence for those dependencies. Security configured
at startup appears in OpenAPI; later overrides do not change the schema, as in
FastAPI.
The [request check example](../learn/examples/interfaces/rest/5-dependencies/2-request-check.md)
declares `Depends(require_request_id)` on a service to check a header before
FastSprout calls its actions. The actions keep their ordinary Python signatures.
See the [DataS dependency example](../learn/examples/interfaces/rest/6-crud/3-custom-crud.md)
to run the same `Depends` callback from a generated route and a custom action.
Path parameters can be declared in FastAPI dependencies, including nested,
route-level, and WebSocket dependencies. To consume them directly from
`Request.path_params` or `WebSocket.path_params`, inject the connection into
the action or a dependency. Declare them as typed arguments if you also want
FastAPI to validate and document them.

`HTTPException` from `fastsprout.interfaces.rest` controls the HTTP status and
detail. OpenAPI includes
statically detectable statuses from actions and native FastAPI dependencies,
including conditional expressions and simple subclasses with a fixed status,
without executing them. The [errors and dependencies example](../learn/examples/interfaces/rest/5-dependencies/1-errors-and-dependencies.md)
checks that OpenAPI includes a dependency's 403 and an action's 404.
For exceptions handled by a registered FastAPI handler,
OpenAPI also detects statically declared statuses in direct returns of native
FastAPI response classes, including conditional returns and handlers that
replace an `HTTPException` status. Handlers registered during startup or before
the first request are included. Dynamic statuses and custom response classes
must be documented explicitly in the route responses. Installed module wheels
containing Python source work without a repository checkout. With debug mode
disabled, unhandled exceptions
produce a 500 response without their internal message unless the application
provides a server error handler. OpenAPI includes statically detected statuses
from that handler and lists a possible 500 response for each HTTP action.
Versioned routes use the application's FastAPI debug setting.

For a bytecode-only wheel, generate OpenAPI descriptions and error metadata
before removing the Python source. Call `write_exception_docs(actions_module)` from
`fastsprout.interfaces.rest.metadata` for the modules that define the actions
or dependencies you want to document. Include each returned
`*.fastsprout-rest.json` file next to the corresponding module in the same
wheel, and regenerate it for each build. Use the same Python version to
generate metadata and compile the module. Normal builds, `-O`, and `-OO`
are supported. FastSprout uses the saved description when the action has no
docstring and the saved errors when it has no source. Both require matching
bytecode. An explicit route description still wins. Runtime request handling
does not require this file.

A separate documentation build can read the metadata from the installed
distribution with the standard library. It does not need to import the module
or start FastAPI.

```python
import json
from importlib.metadata import distribution

inventory = distribution("inventory")
metadata = inventory.locate_file("inventory/actions.fastsprout-rest.json")
document = json.loads(metadata.read_text(encoding="utf-8"))
description = document["descriptions"]["Items.read"]
```

Select the public actions you want to publish. The file may also describe
private functions. Its exception entries are static facts about the action,
not the final HTTP responses after application handlers run. Use the
application's OpenAPI schema for those responses.

Each version's OpenAPI uses the application's configured servers and
`root_path_in_servers` setting. Versioned routes also use its router's default
response class, additional responses, and operation ID generator.
Router settings for redirects, content-type validation, tags, deprecation,
schema visibility, callbacks, webhooks, and custom route classes also apply to
versioned routes.
FastAPI startup and shutdown handlers run while the selected modules are active;
lifespans of included routers are composed with Boot's lifespan.

An action that returns an `AsyncIterator[Item]` or `Iterator[Item]` streams
its items as JSON Lines. FastAPI uses `Item` to validate and document each line.
Closing the response closes the iterator and its action dependencies.
An async generator action, including a method of an action group, remains an
async iterator when called directly. Standalone generator functions also resolve
their dependencies on direct calls. When exposed through a module's facade or
an action group, they use that module's settings and close with the module.
For direct Python calls, use a generator action when a `yield` dependency must
stay open while streaming. A coroutine action that resolves such a dependency
and returns an async iterable raises `FastSproutError`; it cannot transfer the
dependency's lifetime to an existing object. REST manages response streams.
When an action returns a service's generator without a yielding dependency,
the caller receives the same generator, and service dependencies can use the
outer action's arguments within the same module. Decorated generator actions use
a function that returns an async generator, so `inspect.isasyncgenfunction`
returns `False` for the decorated callable.
Pylint reports statically identifiable direct calls as `unmanaged-yield-stream`;
generated modules enable this check.
See the [yield dependency example](../learn/examples/interfaces/rest/7-streaming/4-yield-dependency.md).
For SSE, use `@rest.get(response_class=EventSourceResponse)` with the class
from `fastsprout.interfaces.rest`.
Yield `ServerSentEventSchema` to include an event name, ID, or retry interval.
See the [SSE example](../learn/examples/interfaces/rest/7-streaming/2-server-sent-events.md).
For raw chunks, return a `StreamingResponseSchema` from
`fastsprout.interfaces.rest`, as shown in the
[raw stream example](../learn/examples/interfaces/rest/7-streaming/3-raw-stream.md).
Its dependencies stay
open until the response and its background tasks finish or the client
disconnects. Direct generator actions also keep dependencies open through
background tasks. If a custom decorator wraps the generator outside its REST
declaration, those dependencies can close before the background tasks run.

Use `@rest.websocket("/chat")` for an action that handles a native FastAPI
`WebSocket`. The path is relative to the module major, for example
`/api/chat/v2/chat`. The action accepts and handles the connection itself; its
dependencies stay active until the connection ends. WebSockets are not listed
in OpenAPI. Set `name` and `dependencies` on `@rest.websocket(...)` as with a
FastAPI WebSocket route. Dependencies can also be inherited from the service.
Raise `WebSocketException` from `fastsprout.interfaces.rest` to close the
connection with a code and an optional reason. It is also a `FastSproutError`.
See the [WebSocket example](../learn/examples/interfaces/rest/8-websocket/1-websocket.md).

## CRUD examples

Install the REST and data testing extras to run these examples.

```bash
pip install 'fastsprout[rest,testing-data]'
```

- [CRUD](../learn/examples/interfaces/rest/6-crud/1-crud.md) maps POST, GET, PUT, and DELETE to `DataS` operations.
- [CRUD with join](../learn/examples/interfaces/rest/6-crud/2-crud-join.md) returns each book with its author's name.
- [Custom CRUD](../learn/examples/interfaces/rest/6-crud/3-custom-crud.md) uses generated PATCH and a custom `@rest.patch` action that calls `self.patch`.
- [Pagination](../learn/examples/interfaces/rest/6-crud/4-pagination.md) configures the page returned by the service.
- [Custom action](../learn/examples/interfaces/rest/6-crud/5-custom-action.md) calls a DataS operation alongside generated routes.
- [Bulk operations](../learn/examples/interfaces/rest/6-crud/6-bulk-create.md) use the configured chunk size. `POST /books/bulk` creates records, `PUT` and `PATCH /books/bulk` update the supplied fields for each ID, `POST /books/bulk/upsert` creates or replaces records, and `DELETE /books/bulk` accepts IDs and returns the number deleted. PATCH uses the configured patch schema.
- [Selected operations](../learn/examples/interfaces/rest/6-crud/10-selected-operations.md) expose reads without publishing write endpoints.

Pylint reports `reserved-bulk-route` when a declared route conflicts with a generated bulk route that it can identify statically.

Opt in to generated routes by declaring the entity on the service.

```python
from fastsprout.actions import DataS
from fastsprout.interfaces.rest import rest


@rest
class BooksService(DataS[BookEntity]): ...
```

REST uses `/books` for collection GET and POST, and `/books/{id}` for item GET,
PUT, and DELETE. It registers enabled operations and derives the HTTP schemas
from the entity and `DataS` settings. A custom `patch_schema` enables a PATCH
endpoint that invokes `DataS.patch`. The URLs are relative to the module's
versioned mount.

Use `@rest.datas(operations={"get", "list"})` to expose only those DataS operations
through REST. This selection also applies to overridden CRUD methods; custom
actions remain available. It does not change the service's own operations or
enable operations disabled by `DataS.options(...)`.
Pylint reports `invalid-rest-selection-target` when this selection is applied
to a function or a class that it can identify as not being a DataS service.

Configure the create, update, and PATCH inputs on the service:

```python
@rest
class BooksService(DataS[BookEntity]):
    config = DataS.options(
        create_schema=BookCreateSchema,
        update_schema=BookUpdateSchema,
        patch_schema=BookPatchSchema,
    )
```

The create schema applies to `self.create(payload)`, `self.bulk_create(...)`,
and the generated POST endpoints. The update schema applies to
`self.update(id, payload)`, `self.bulk_update(...)`, and the PUT endpoints.
The patch schema applies to
`self.patch(id, payload)`, `self.bulk_patch(...)`, and the PATCH endpoints.
See the runnable [create schema](../learn/examples/interfaces/rest/6-crud/7-create-schema.md)
and [update schema](../learn/examples/interfaces/rest/6-crud/8-update-schema.md)
examples. For a typed read DTO, declare `DataS[BookEntity, BookRead]` and set
`read_schema=BookRead` in `DataS.options(...)`, as in the
[read schema example](../learn/examples/interfaces/rest/6-crud/9-read-schema.md).
To allow an override with a different result type, declare both possible types:

```python
from fastsprout.actions.service.datas.types import DataSConfiguration


class BooksService(DataS[BookEntity, BookEntity | BookRead]):
    config: DataSConfiguration[BookEntity, BookEntity | BookRead] = (
        DataS.options(read_schema=BookRead)
    )


books = BooksService(read=BookEntity)
```

The result type then covers both the configured DTO and the override.

Item PUT replaces the fields present in the request and keeps omitted fields.
For example, `{"title": "Dune Messiah"}` changes the title without resetting
the book's author. Explicit `null` still requires a nullable field.

Use `DataS.options(page=BookPageSchema)` to configure a `Page[BookEntity]`
subclass for collection responses. Other page types are rejected during
configuration. The same setting applies when the service is called directly.
The `operations` option accepts a `frozenset` of
`DataSOperation` names; an unknown name raises `FastSproutError` during
configuration.
The `invalid-datas-chunk-size` Pylint rule reports statically known invalid
chunk sizes in DataS settings. Values determined at
runtime are checked during configuration.
The `invalid-datas-operations` rule also reports statically known invalid
operation names and collection types. `invalid-datas-dependencies` catches
known invalid dependency collections and missing `Depends(...)` markers.
`invalid-datas-page-schema` reports page models that are known not to inherit
from `Page`. `invalid-datas-schema` reports schema values known not to be
FastSprout schemas or entities.
`invalid-datas-filter-schema` checks the `filter_schema` attribute on DataS
services. Assign a `BaseSchema` subclass or `None`. Passing an instance such
as `BookFilterSchema()` triggers the diagnostic.
`invalid-datas-joins` reports invalid join collections and obvious non-join
entries.

An explicit REST decorator on an overridden `DataS` operation takes precedence.
Inside a service, expose custom routes through `@rest` decorators. Keep a
native `APIRouter` at the application level.
Declare the entity on `DataS[BookEntity]`. Put shared settings such as
`chunk_size`, `joins` and `dependencies` in `DataS.options(...)`. Use
`@rest.datas(operations=...)` to restrict the HTTP routes.

```python
@rest.datas(operations={"get", "list"})
class BooksService(DataS[BookEntity]):
    config = DataS.options(chunk_size=500)
```

The `rest-datas-declaration` rule reports repeated selections, positional
entities and service settings passed to the decorator. Generated modules
enable these checks.
For an existing project, install `fastsprout[dev]` and configure Pylint:

```toml
[tool.pylint.main]
load-plugins = ["fastsprout.dev.rules"]
```

`fastsprout.dev.rules` includes the naming, module, and interface rules. In
FastSprout 0.4.0, it replaces `fastsprout.boot.lint` and its `interfaces` and
`rest_routes` plugins. Install the same development extra in CI and in the
environment used by your editor's Pylint integration.

The `local-facade-service` rule reports an unassigned facade field whose
postponed annotation refers to a function-local service. Define the service at
module scope or assign an instance to the field so activation can find it.

Joins apply to generated GET, POST, PUT, and PATCH responses.

```python
from fastsprout.actions import DataS, Join
from fastsprout.core import UUID, Field, ReadField
from fastsprout.data import Relationship
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.interfaces.rest import rest


class BookEntity(SQLEntity[UUID]):
    author: Field[AuthorEntity] = Relationship()
    author_id: ReadField[UUID | None] = ReadField(default=None)


@rest
class BooksService(DataS[BookEntity]):
    config = DataS.options(
        joins=(Join(BookEntity.author_id, AuthorEntity, name="author"),)
    )
```

`Relationship()` creates the SQL foreign key. Annotating `author_id` exposes
it as a typed, read-only field for `Join`. Collection reads
load related rows in one batch per declaration. The response includes
`null` when the related row is missing. The response exposes the key inside
`author.id`. Request bodies follow the configured DataS write schemas. To
accept `author_id` in a request, declare it as a writable `Field` or include
it in the configured write schema. DELETE returns `204 No Content`.

See the [REST API reference](../api/interfaces/rest.md) for the public entry points.
Use the [REST pytest example](../learn/examples/testing/4-interfaces/1-rest.md)
to test the API without opening a port.

## Start a module from OpenAPI

Save this OpenAPI 3 document as `openapi.json`.

```json
{
  "openapi": "3.1.0",
  "info": {"title": "Inventory", "version": "0.1.0"},
  "paths": {
    "/items/{id}": {
      "get": {
        "operationId": "getItem",
        "parameters": [
          {"in": "path", "name": "id", "required": true,
           "schema": {"type": "integer", "minimum": 1}}
        ],
        "responses": {
          "200": {
            "description": "One item",
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Item"}}}
          }
        }
      }
    }
  },
  "components": {
    "schemas": {
      "Item": {"type": "object", "required": ["name"], "properties": {"name": {"type": "string"}}}
    }
  }
}
```

```bash
fastsprout boot new inventory --openapi openapi.json
cd inventory
uv sync --extra runtime
uv run --no-sync fastsprout boot run --application inventory.boot:boot
```

Open `/api/inventory/v0/openapi.json` to inspect the generated routes.
`GET /api/inventory/v0/items/0` fails validation with HTTP 422.
`GET /api/inventory/v0/items/1` returns HTTP 501 until you implement
`get_item` in `src/inventory/actions/service.py`. Replace its placeholder
test in `src/tests/test_operations.py` when you implement the action.

The generated `InventoryService` uses [`@all_in`](../api/interfaces/common.md#share-a-service-across-interfaces).
Its methods retain the HTTP paths from the contract. Other interfaces see
the same request schemas. The generated Boot configuration starts REST only.

This command creates a server package once. It accepts local OpenAPI 3.0
and 3.1 JSON with object schemas, local schema references, path and query
parameters, required JSON object bodies and one success response per action
(200, 201, 202 or 204). Boot uses the package name and major version for
the route prefix. It does not import server URLs, error handlers or
authentication. Documents requiring security schemes are rejected.

### Add only the service to an existing project

Use the same [OpenAPI document](#start-a-module-from-openapi) to generate a
Python package inside your source tree.

```bash
fastsprout boot generate service openapi.json --output src/inventory
```

The package contains `inventory/actions/service.py` and
`inventory/contracts/schemas.py`. Boot uses the destination name for
`InventoryService`. Your existing project supplies the entry point and
chooses which interfaces to run. The command refuses to overwrite an existing
directory. Without `--output`, it writes to `generated/openapi`.
