# Interfaces Common API

Use `fastsprout.interfaces.common` to implement an interface that receives
bound actions from Boot.

::: fastsprout.interfaces.common
    options:
      show_root_heading: false
      show_root_toc_entry: false
      members:
        - ActionAdapterable
        - ActionScopeable
        - ModuleSelectionable
        - ModuleSelection
        - BoundAction
        - ActionGroup
        - Binding
        - Operation
        - declare_action
        - operation

## Network

[Share a worker with Network](../../guide/rest.md#share-a-worker-with-network)
shows how to select modules and mount applications by prefix.

::: fastsprout.interfaces.common.implementation.network.Network
    options:
      members:
        - __init__
        - include
        - asgi

::: fastsprout.interfaces.common.protocols.network.HTTPMountable

::: fastsprout.interfaces.common.protocols.network.Listenable
