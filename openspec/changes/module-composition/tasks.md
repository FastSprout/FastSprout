# Tasks

- [x] Resolve selected and installed dependency modules, activate each once using module-owned configuration and native injection, and test composition, missing providers, cycles, conflicting declarations and startup cleanup.
- [x] Add structural composition protocols, named entry-point constants, runtime validation and alias-safe discovery; verify independent implementations and concrete Boot/host typing with mypy and basedpyright.
- [x] Reject implicit facade injection outside the active dependency graph while allowing explicit module-configured providers.
- [x] Propagate independent adapter cancellation and join peer adapters before closing module resources.
- [x] Check presence of active installed-package requirements without activating ordinary packages or inactive requirements.
- [x] Close suspended module streams during shutdown, preserving settings and the shutdown error.
- [x] Export Boot from the public package without loading the runtime for protocol-only consumers.
- [x] Diagnose missing or mismatched metadata names for required installed modules before activation.
- [x] Isolate entry-point encoding failures to the affected selected or required module and preserve readable contracts.
- [x] Recover readable entries after malformed metadata assignments and report damaged module groups only for the affected graph.
- [x] Ship the existing static action re-export rules as an opt-in Pylint plugin and verify wheel use.
- [x] Release facade instances after module teardown even if an adapter retains its closed host.

- [x] Isolate unreadable distribution metadata from healthy module selections and report failures for affected graphs.
- [x] Verify malformed, indirect, or ambiguous ownership declarations do not produce speculative diagnostics, and recovered entries still reference the installed distribution.
- [x] Check statically inferable property constructor getters and stay silent for unresolved getters or invalid group hierarchy.
- [x] Deliver two typed example distributions with locked local development, facade import rules, independent wheels, and a Boot adapter that selects only the consumer.
- [x] Verify the documented Boot example in clean Python 3.12–3.14 environments with real pip requesting only the consumer wheel and resolving its versioned module dependency. Verify pip rejects a conflicting provider version constraint.
- [x] Verify two adapters share the installed modules while keeping concurrent request contexts distinct, and one adapter finishing does not close the other adapter's host.
- [x] Provide standalone GitLab and GitHub CI examples for A and B, and verify locally that their trigger rules and job commands match.
- [x] Package facade export and import-boundary rules with the Pylint plugin and verify their use outside the repository.
- [x] Reject a required implementation-only package before activation without blocking unrelated inline modules.
- [x] Diagnose missing or unreadable recorded entry points in required packages without blocking unrelated inline selections.
- [x] Reject a selected facade whose matching installed contract has no distribution Name, without rejecting unrelated inline selections.
- [x] Verify framework code and both independent module examples with the repository type gate on Python 3.12–3.14, without adding the example distributions to framework dependencies.
- [x] Verify Boot, Modular and independent example tests with repository lint rules, including required installation metadata and shared request context.
- [x] Verify type completeness of Boot and its optional Pylint plugin from the installed wheel.
