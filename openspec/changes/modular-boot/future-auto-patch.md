# Deferred: automatic PATCH

This feature is postponed and is not part of the current REST implementation.
Until it is implemented, PATCH is declared on a separate action.

The planned feature applies only to CRUD services (`DataS`). A combined
PUT/PATCH declaration would use an unambiguous GET or Query in the same service
to read the existing object, merge only submitted fields, validate the full
model, and call PUT. Missing or ambiguous readers must fail at startup.

The design must preserve Pydantic validators, aliases, typed extras and native
request errors without re-running transformations on unchanged values or
leaking reader data. GET's request parameters and security dependencies must
remain effective for PATCH. A read followed by a write does not itself provide
transactional protection against concurrent writers.

Before implementation, resolve how to distinguish trusted reader results from
objects created without validation, and how model-level validators that modify
unchanged fields interact with field validators. Add request, validation,
security, concurrency and OpenAPI tests for the agreed behavior.
