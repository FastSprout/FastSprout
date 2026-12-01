# Design

Adapters select modules with `include` and Boot receives the adapters. `Boot` is exported from `fastsprout.boot.implementation`; importing the existing public protocols from `fastsprout.boot` continues to leave the implementation unloaded. Boot reads installed distribution requirements and the `fastsprout.modules` and `fastsprout.implementations` entry points to identify local module dependencies. It does not copy the package dependency graph into Module or forward settings through adapters.

ModuleGraphable lives in the composition protocol module and is used only by Boot internals. CompositionHostable and ModuleGraphable describe the capabilities used by the implementation; independent classes can implement them without inheritance. Entry-point names are declared once in Boot constants. Loaded values are checked against the facade and module contracts before use, and matching does not assume a shared import prefix.

The graph is validated before activation. Each module uses a fresh native injector configured with its own settings and providers. Direct dependency facades are injected from earlier activations, and constructor resources stay open until adapters finish. Adapters retain their own selections; resolving a dependency does not add it to those selections.

Pip dependency metadata records package requirements, not actual API usage or the extras selected at installation. Remote provider selection, call-time action ownership, invocation isolation and complete adapter shutdown semantics remain separate work.

Inline modules may have no distribution. Discovery ignores broken unrelated facade entries and rejects multiple distributions exposing a selected or required facade. Boot and standalone modules share facade construction and provider type diagnostics.
