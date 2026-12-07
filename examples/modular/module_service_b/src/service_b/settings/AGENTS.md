# Settings rules

Declare typed module settings and validation here. Use domain values where
needed; keep settings independent of actions, facade and operation contracts.
Framework bootstrap supplies settings during explicit activation.

Do not instantiate settings, read environment files or create connections at
import time. Keep deployment bindings outside business settings. Update the
optional exporter target and documentation when the settings class is added or
renamed; use explicit example values for generated environment files.
