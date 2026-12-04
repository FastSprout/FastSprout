## Decision

Explicit dependency markers already name their providers and do not require field type resolution. For implicit markers, read class annotations without forcing unresolved names, select the required fields, and resolve those fields in the namespace of the class that declared them. Preserve the existing treatment of Annotated and inherited fields.

On Python 3.14, retrieving lazy class annotations may execute annotation expressions even in forward-reference format. This change does not promise to avoid side effects from arbitrary expressions when an implicit marker requires inspection; ordinary deferred type-only names remain supported.
