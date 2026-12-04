## Decision

Cache weak action values by group and dependency marker identities and retain the group from each bound action. The strong owner reference prevents identity reuse while an action exists without rooting an otherwise unreachable group-action cycle. Reuse each live bound action for its dependency marker sequence, preserving previous references and group isolation. The action retains its markers, preventing identity reuse while the cache entry exists.
