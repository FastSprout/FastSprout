## Decision

Track the facade in the current context from the start of construction until cleanup finishes. A second declaration of that facade cannot bypass the check. Contexts inherited while it is active observe the same lifetime. Once it closes, those contexts can open the module again. Independent contexts may open it concurrently.
