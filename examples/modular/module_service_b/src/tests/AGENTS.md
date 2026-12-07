# Test rules

Mirror the source responsibilities under `tests/service_b`. Put shared fixtures
in the nearest `conftest.py`; reuse them across test packages instead of copying
setup. Test packages need not follow production dependency ordering.

Use pytest with `fastsprout.testing` helpers. Separate setup, execution and
assertions; reuse typed `given`, `when` and `then` phases for shared scenarios.
Keep fixture and result types precise.

Prioritize the local monolith flow, public imports, module settings isolation,
invocation context isolation and resource cleanup. Add middleware and
two-process acceptance tests when their OpenSpec changes are implemented. Avoid tests that only
repeat declarations or assert that scaffold files exist.
