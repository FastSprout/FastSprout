## Decision

Track whether the existing invocation cache is active. Copied task contexts share that lifetime state, so a call made after its owner ends starts a fresh cache and resource stack. Keep the original cache and resources available until cleanup finishes, and continue to share them for nested calls while active.
