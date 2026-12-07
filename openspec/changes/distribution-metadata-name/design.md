## Decision

Keep nameless module entry points separate during discovery. Compare their facade objects with selected facades, and use the standard distribution lookup for required package names when nameless entries are present. Reject a selected or required nameless module before activation; unrelated nameless entries do not block startup. Distributions without module entry points remain outside module discovery.
