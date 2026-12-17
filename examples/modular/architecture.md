# Module contracts, implementations and activation

A's public facade exports the callable pricing contract, request and result
schemas, domain errors and settings. B imports those names from
`service_a.facade`, including for type checking.

Each module declares its facade and settings class in `module.py`. Settings are
loaded when the module starts; importing its declaration creates no settings or
resources. The `configure(injector)` callback binds callable protocols to native
actions. Tests can pass a settings instance to `Module(Facade, settings,
configure=configure)`.

## Installed module discovery

The `fastsprout.modules` entry points identify public facades. The matching
`fastsprout.implementations` entries identify local module declarations.
An adapter calls `include(*modules)` to select the modules it exposes.
`await Boot(adapter).run()` follows the installed package requirements and
activates dependencies first. With only B included, Boot activates A internally.

## Pricing and quotes

1. B receives a quote request and resolves A's facade through `Depends`.
2. A checks the quantity and calculates a price using its settings.
3. B checks the customer's budget and its own configured limit.
4. B returns a typed quote containing A's price.

The two actions share the same invocation ID through `Context`. Independent
requests use separate contexts and release their resources at completion.
The adapter receives the active facade from `host.get(ServiceBFacade)`.
Callbacks retained past shutdown raise a FastSprout error.

The [quote tests](module_service_b/src/tests/service_b/actions/test_prepare_quote.py)
exercise this flow, including concurrent requests, rejection and shutdown.
Middleware integration and separate-process execution are tracked in OpenSpec.
