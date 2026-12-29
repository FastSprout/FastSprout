# REST Examples

Run the examples from the repository root. The HTTP examples use
FastSprout's `TestREST` to run the application lifespan and send requests in-process.
The WebSocket example uses FastAPI's WebSocket test client.

```bash
uv run --extra rest --extra testing python examples/interfaces/rest/01_decorators/01_action.py
```

To serve [01_validate_request.py](03_requests/01_validate_request.py) over HTTP, start Gunicorn.

```bash
uv run --extra rest gunicorn -k asgi --asgi-lifespan on examples.interfaces.rest.03_requests.01_validate_request:app
```

Open `http://127.0.0.1:8000/api/01-validate-request/v0/docs` for Swagger UI.

## 1. Decorators

| File | Shows |
| --- | --- |
| [01_decorators/01_action.py](01_decorators/01_action.py) | Expose one action with an explicit HTTP method and status. |
| [01_decorators/02_service.py](01_decorators/02_service.py) | Expose a service with the default POST method. |
| [01_decorators/03_facade.py](01_decorators/03_facade.py) | Expose module actions independently of its public facade. |
| [01_decorators/04_selected_methods.py](01_decorators/04_selected_methods.py) | Expose selected service methods while keeping other actions local. |
| [01_decorators/05_http_methods.py](01_decorators/05_http_methods.py) | Declare individual PUT and DELETE routes. |

## 2. Routing

| File | Shows |
| --- | --- |
| [02_routing/01_nested_routes.py](02_routing/01_nested_routes.py) | Use a service hierarchy to derive a nested REST route. |
| [02_routing/02_path_parameter.py](02_routing/02_path_parameter.py) | Validate a path parameter from a typed request. |

## 3. Requests

| File | Shows |
| --- | --- |
| [03_requests/01_validate_request.py](03_requests/01_validate_request.py) | Validate a JSON request with a FastSprout schema and return a typed result. |
| [03_requests/02_query.py](03_requests/02_query.py) | Validate query parameters on a REST action. |
| [03_requests/03_form.py](03_requests/03_form.py) | Accept form fields with FastAPI validation. |
| [03_requests/04_upload.py](03_requests/04_upload.py) | Read an uploaded file in chunks with DataF. |
| [03_requests/05_optional_upload.py](03_requests/05_optional_upload.py) | Accept an optional document as a multipart upload. |
| [03_requests/06_cookies.py](03_requests/06_cookies.py) | Read and validate request cookies. |
| [03_requests/07_body.py](03_requests/07_body.py) | Read an explicitly embedded request body. |
| [03_requests/08_file.py](03_requests/08_file.py) | Accept an upload under an explicit multipart field name. |
| [03_requests/09_path_marker.py](03_requests/09_path_marker.py) | Validate a path parameter with FastAPI's Path marker. |

## 4. Responses

| File | Shows |
| --- | --- |
| [04_responses/01_response_types.py](04_responses/01_response_types.py) | Return typed data or a custom FastAPI response from one action. |
| [04_responses/02_custom_response.py](04_responses/02_custom_response.py) | Return a custom FastAPI response from a versioned REST action. |
| [04_responses/03_download.py](04_responses/03_download.py) | Return an uploaded document as a downloadable attachment. |

## 5. Dependencies

| File | Shows |
| --- | --- |
| [05_dependencies/01_errors_and_dependencies.py](05_dependencies/01_errors_and_dependencies.py) | Document errors raised by a FastAPI dependency and a REST action. |
| [05_dependencies/02_request_check.py](05_dependencies/02_request_check.py) | Check a FastAPI request before calling a REST action. |
| [05_dependencies/03_service_dependency.py](05_dependencies/03_service_dependency.py) | Inject the result of a function into a REST service action. |
| [05_dependencies/04_request_settings.py](05_dependencies/04_request_settings.py) | Use module settings in a request dependency. |
| [05_dependencies/05_service_field.py](05_dependencies/05_service_field.py) | Share a dependency across the actions of a service. |
| [05_dependencies/06_class_dependency.py](05_dependencies/06_class_dependency.py) | Inject a request-aware class into a service. |
| [05_dependencies/07_middleware.py](05_dependencies/07_middleware.py) | Observe an action result before its dependency closes. |
| [05_dependencies/08_service_factory.py](05_dependencies/08_service_factory.py) | Create a nested service with a typed dependency factory. |
| [05_dependencies/09_route_settings.py](05_dependencies/09_route_settings.py) | Authorize REST service routes using module settings. |

## 6. CRUD

| File | Shows |
| --- | --- |
| [06_crud/01_crud.py](06_crud/01_crud.py) | Create, read, update, and delete a book over HTTP using the testing-data extra. |
| [06_crud/02_crud_join.py](06_crud/02_crud_join.py) | Return the author when writing and reading books. |
| [06_crud/03_custom_crud.py](06_crud/03_custom_crud.py) | Patch a product through generated CRUD and a custom REST action. |
| [06_crud/04_pagination.py](06_crud/04_pagination.py) | Configure the page returned by a CRUD service. |
| [06_crud/05_custom_action.py](06_crud/05_custom_action.py) | Add a custom action alongside the generated CRUD routes. |
| [06_crud/06_bulk_create.py](06_crud/06_bulk_create.py) | Create, update, patch, upsert, and delete books in batches. |
| [06_crud/07_create_schema.py](06_crud/07_create_schema.py) | Validate CRUD creation with a dedicated schema. |
| [06_crud/08_update_schema.py](06_crud/08_update_schema.py) | Validate CRUD updates with a dedicated schema. |
| [06_crud/09_read_schema.py](06_crud/09_read_schema.py) | Return a typed read DTO from a CRUD service. |
| [06_crud/10_selected_operations.py](06_crud/10_selected_operations.py) | Expose selected CRUD operations while keeping DataS unchanged. |

## 7. Streaming

| File | Shows |
| --- | --- |
| [07_streaming/01_stream.py](07_streaming/01_stream.py) | Stream typed results as JSON Lines with FastAPI. |
| [07_streaming/02_server_sent_events.py](07_streaming/02_server_sent_events.py) | Send typed events over a server-sent event stream. |
| [07_streaming/03_raw_stream.py](07_streaming/03_raw_stream.py) | Stream raw bytes with a typed response. |
| [07_streaming/04_yield_dependency.py](07_streaming/04_yield_dependency.py) | Keep a yield dependency open while streaming prices. |

## 8. Websocket

| File | Shows |
| --- | --- |
| [08_websocket/01_websocket.py](08_websocket/01_websocket.py) | Receive a message over WebSocket and send a reply. |

## 9. Application

| File | Shows |
| --- | --- |
| [09_application/01_native_router.py](09_application/01_native_router.py) | Add GET /items with FastAPI's APIRouter. |
| [09_application/02_cors.py](09_application/02_cors.py) | Add FastAPI CORS middleware to the REST application. |
| [09_application/03_exception_handler.py](09_application/03_exception_handler.py) | Handle a domain error with a FastSprout exception handler. |
| [09_application/04_background_task.py](09_application/04_background_task.py) | Run a background task after returning a REST response. |
| [09_application/05_multiple_modules.py](09_application/05_multiple_modules.py) | Serve two modules through one REST interface. |

## 10. Security

| File | Shows |
| --- | --- |
| [10_security/01_bearer.py](10_security/01_bearer.py) | Require a bearer token with FastAPI security dependencies. |
| [10_security/02_security_settings.py](10_security/02_security_settings.py) | Use module settings in a FastAPI security dependency. |
| [10_security/03_module_dependency.py](10_security/03_module_dependency.py) | Use a module dependency in a REST security provider. |
| [10_security/04_callable_dependency.py](10_security/04_callable_dependency.py) | Use a callable object with module settings in a security provider. |
| [10_security/05_core_dependency.py](10_security/05_core_dependency.py) | Use native HTTP security inside a FastSprout dependency. |
| [10_security/06_security_context.py](10_security/06_security_context.py) | Share an action context with native HTTP security. |
| [10_security/07_basic.py](10_security/07_basic.py) | Protect an action with HTTP Basic authentication. |
| [10_security/08_api_key_header.py](10_security/08_api_key_header.py) | Require an API key from a request header. |
| [10_security/09_api_key_query.py](10_security/09_api_key_query.py) | Require an API key from a query parameter. |
| [10_security/10_api_key_cookie.py](10_security/10_api_key_cookie.py) | Require an API key from a cookie. |
| [10_security/11_oauth2_password.py](10_security/11_oauth2_password.py) | Require an OAuth2 bearer token and declare its scope. |
| [10_security/12_oauth2_authorization_code.py](10_security/12_oauth2_authorization_code.py) | Declare an OAuth2 authorization-code security scheme. |
| [10_security/13_openid_connect.py](10_security/13_openid_connect.py) | Read an OpenID Connect authorization header. |
| [10_security/14_http_digest.py](10_security/14_http_digest.py) | Read a Digest authorization header. |
| [10_security/15_oauth2.py](10_security/15_oauth2.py) | Read an authorization header using the OAuth2 base scheme. |
| [10_security/16_oauth2_password_forms.py](10_security/16_oauth2_password_forms.py) | Compare OAuth2 password forms with and without a required grant type. |
