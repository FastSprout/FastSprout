## Decision

Key the existing weak-value cache by instance identity. The bound action already retains its instance, so an identity cannot be reused while its cached action is alive. Avoid a strong cache key that keeps an otherwise unreachable group-action cycle alive.
